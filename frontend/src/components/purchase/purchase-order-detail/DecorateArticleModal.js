import React from 'react';
import { Sparkles } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { pickApplicableDecorations } from '../../shared/decorationFields';

const DecorateArticleModal = ({
  order,
  decorateItemIndex,
  decorateForm,
  setDecorateForm,
  decorationName,
  setDecorationName,
  customerDecorations,
  savingDecoration,
  // Kernfelder + sichtbare Template-Felder, in der Page aufgebaut
  decorateFields = [],
  onSaveDecoration,
  onResetDecoration,
  onClose,
}) => {
  const item = order.items[decorateItemIndex];
  if (!item) return null;

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal max-w-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3 className="modal-title flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-purple-600" />
            Artikel schmücken – {item.article_name}
          </h3>
        </div>
        <div className="modal-body space-y-4">
          {customerDecorations.length > 0 && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">Gespeicherte Schmückungen für Kunden (Bestellung)</label>
              <div className="max-h-32 overflow-y-auto border rounded-lg divide-y">
                {customerDecorations.map(d => (
                  <button key={d.id} type="button" onClick={() => {
                    // Nur Felder übernehmen, die es an dieser Position gibt –
                    // sonst wandern Fremdschlüssel eines anderen Templates mit.
                    setDecorateForm(pickApplicableDecorations(d.decorations, decorateFields));
                    setDecorationName(d.decoration_name || d.decorated_number || '');
                  }}
                    className="w-full text-left p-2 hover:bg-purple-50 text-sm flex justify-between items-center">
                    <span><strong>{d.decoration_name || d.decorated_number}</strong> – {d.article_name || 'Artikel'}</span>
                    <span className="text-xs text-gray-500">{Object.keys(d.decorations || {}).length} Ergänzungen</span>
                  </button>
                ))}
              </div>
            </div>
          )}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Name der Schmückung <span className="text-red-500">*</span></label>
            <Input className="h-9" data-testid="decoration-name-input"
              placeholder="z.B. Kundenlogo Rot, Weihnachtsedition..."
              value={decorationName}
              onChange={(e) => setDecorationName(e.target.value)} />
          </div>
          <div className="border-t pt-4">
            <p className="text-sm text-gray-600 mb-3">Ergänzen Sie die Produkteigenschaften. Der Originalwert bleibt erhalten.</p>
            {decorateFields.length === 0 ? (
              <p className="text-sm text-gray-400">Diese Position hat keine schmückbaren Eigenschaften.</p>
            ) : (
              <div className="space-y-3 max-h-72 overflow-y-auto pr-1">
                {decorateFields.map(field => (
                  <div key={field.key} className="flex items-center gap-3">
                    <label className="w-32 text-sm text-gray-600 font-medium shrink-0">{field.label}</label>
                    <span className="text-sm text-gray-800 shrink-0 max-w-[10rem] truncate" title={field.displayValue}>
                      {field.displayValue}
                    </span>
                    <Input className="flex-1 h-8 text-sm" placeholder="Ergänzung..."
                      value={decorateForm[field.key] || ''}
                      onChange={(e) => setDecorateForm(prev => {
                        const next = { ...prev };
                        if (e.target.value) next[field.key] = e.target.value; else delete next[field.key];
                        return next;
                      })}
                      data-testid={`decoration-input-${field.key}`} />
                  </div>
                ))}
              </div>
            )}
          </div>
          {Object.keys(decorateForm).length > 0 && (
            <div className="bg-purple-50 border border-purple-200 rounded-lg p-3">
              <p className="text-xs font-medium text-purple-700 mb-1">Vorschau:</p>
              {Object.entries(decorateForm).map(([key, val]) => {
                const field = decorateFields.find(f => f.key === key);
                return (
                  <p key={key} className="text-sm">
                    {field?.label || key}: {field?.displayValue ?? ''} <strong>{val}</strong>
                  </p>
                );
              })}
            </div>
          )}
        </div>
        <div className="modal-footer flex justify-between">
          <div>
            {item.decorations && Object.keys(item.decorations).length > 0 && (
              <Button variant="outline" onClick={onResetDecoration} disabled={savingDecoration}
                className="text-red-600 border-red-300 hover:bg-red-50">
                Schmückung zurücksetzen
              </Button>
            )}
          </div>
          <div className="flex gap-2">
            <Button variant="ghost" onClick={onClose}>Abbrechen</Button>
            <Button onClick={onSaveDecoration} disabled={savingDecoration || Object.keys(decorateForm).length === 0 || !decorationName?.trim()}
              className="bg-purple-600 hover:bg-purple-700">
              <Sparkles className="h-4 w-4 mr-2" />{savingDecoration ? 'Speichern...' : 'Schmückung speichern'}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default DecorateArticleModal;
