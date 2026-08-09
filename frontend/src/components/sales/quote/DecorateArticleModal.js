import React, { useState, useEffect } from 'react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Sparkles } from 'lucide-react';

import { useConfirm } from '../../../hooks/useConfirm';
import { loadTemplateSchema } from '../../shared/templateSchema';
import { buildDecoratableFields, pickApplicableDecorations } from '../../shared/decorationFields';

const DecorateArticleModal = ({ show, onClose, quote, quoteId, apiClient, toast, resolveProperty, itemIndex, onDataRefresh, saveEndpoint: saveProp }) => {
  const saveEndpoint = saveProp || `/sales-quotes/${quoteId}`;
  const [decorateForm, setDecorateForm] = useState({});
  const confirm = useConfirm();
  const [decorationName, setDecorationName] = useState('');
  const [customerDecorations, setCustomerDecorations] = useState([]);
  const [savingDecoration, setSavingDecoration] = useState(false);
  const [schema, setSchema] = useState(null);

  useEffect(() => {
    if (show && quote && itemIndex !== null) initModal();
  }, [show, itemIndex]);

  const initModal = async () => {
    try {
      const res = await apiClient.get(`/decorated-articles?customer_id=${quote.customer_id}&version=angebot`);
      setCustomerDecorations(res.data || []);
    } catch { setCustomerDecorations([]); }
    const item = quote.items[itemIndex];
    // Template-Schema laden, damit auch die dynamischen Produktfelder
    // geschmückt werden können (Label + aufgelöster Originalwert).
    setSchema(await loadTemplateSchema(apiClient, item?.template_id, item?.template_version));
    setDecorateForm(item?.decorations || {});
    setDecorationName(item?.decoration_name || '');
  };

  /** Schmückbare Felder dieser Position: Kernfelder + sichtbare Template-Felder. */
  const decoratableFields = buildDecoratableFields(
    itemIndex !== null ? quote?.items?.[itemIndex] : null,
    schema,
    resolveProperty,
  );

  const applyExistingDecoration = (decoration) => {
    // Nur Felder übernehmen, die es an DIESER Position gibt – eine Schmückung
    // aus einem Artikel mit anderem Template würde sonst unsichtbare
    // Fremdschlüssel mitschleppen.
    setDecorateForm(pickApplicableDecorations(decoration.decorations, decoratableFields));
    setDecorationName(decoration.decoration_name || decoration.decorated_number || '');
  };

  const saveDecoration = async () => {
    setSavingDecoration(true);
    try {
      const item = quote.items[itemIndex];
      const res = await apiClient.post('/decorated-articles', {
        customer_id: quote.customer_id,
        customer_name: quote.customer_name,
        article_id: item.article_id,
        article_name: item.article_name,
        variant_id: item.variant_id,
        variant_number: item.variant_number,
        version: 'angebot',
        decoration_name: decorationName,
        decorations: decorateForm,
        // Originalwerte für den Kundenreiter ("Original → Ergänzung"); für
        // Template-Felder ist das der aufgelöste Anzeigewert, nicht der Rohwert.
        source_specs: decoratableFields.reduce((acc, f) => {
          if (decorateForm[f.key]) acc[f.key] = f.displayValue;
          return acc;
        }, {})
      });
      const updatedItems = [...quote.items];
      updatedItems[itemIndex] = {
        ...updatedItems[itemIndex],
        decorated_article_id: res.data.id,
        decorated_number: res.data.decorated_number,
        decoration_name: res.data.decoration_name || decorationName,
        decorations: decorateForm
      };
      await apiClient.put(saveEndpoint, { ...quote, items: updatedItems });
      await onDataRefresh();
      onClose();
      toast({ title: "Gespeichert", description: `Schmückung "${decorationName}" erstellt` });
    } catch (error) {
      toast({ title: "Fehler", description: "Konnte nicht gespeichert werden", variant: "destructive" });
    } finally {
      setSavingDecoration(false);
    }
  };

  const resetDecoration = async () => {
    if (!(await confirm('Schmückung wirklich zurücksetzen?'))) return;
    setSavingDecoration(true);
    try {
      const updatedItems = [...quote.items];
      updatedItems[itemIndex] = {
        ...updatedItems[itemIndex],
        decorated_article_id: null,
        decorated_number: null,
        decoration_name: null,
        decorations: {}
      };
      await apiClient.put(saveEndpoint, { ...quote, items: updatedItems });
      await onDataRefresh();
      onClose();
      toast({ title: "Zurückgesetzt", description: "Schmückung wurde entfernt" });
    } catch (error) {
      toast({ title: "Fehler", description: "Konnte nicht zurückgesetzt werden", variant: "destructive" });
    } finally {
      setSavingDecoration(false);
    }
  };

  if (!show || itemIndex === null) return null;

  const item = quote.items[itemIndex];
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
          {/* Existing decorations for this customer */}
          {customerDecorations.length > 0 && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">Gespeicherte Schmückungen für {quote.customer_name}</label>
              <div className="max-h-32 overflow-y-auto border rounded-lg divide-y">
                {customerDecorations.map(d => (
                  <button key={d.id} type="button" onClick={() => applyExistingDecoration(d)}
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
            <Input
              data-testid="decoration-name-input"
              className="h-9"
              placeholder="z.B. Kundenlogo Rot, Weihnachtsedition..."
              value={decorationName}
              onChange={(e) => setDecorationName(e.target.value)}
            />
          </div>

          <div className="border-t pt-4">
            <p className="text-sm text-gray-600 mb-3">Ergänzen Sie die Produkteigenschaften. Der Originalwert bleibt erhalten, Ihr Text wird angehängt.</p>
            {decoratableFields.length === 0 ? (
              <p className="text-sm text-gray-400">Diese Position hat keine schmückbaren Eigenschaften.</p>
            ) : (
              <div className="space-y-3 max-h-72 overflow-y-auto pr-1">
                {decoratableFields.map(field => (
                  <div key={field.key} className="flex items-center gap-3">
                    <label className="w-32 text-sm text-gray-600 font-medium shrink-0">{field.label}</label>
                    <span className="text-sm text-gray-800 shrink-0 max-w-[10rem] truncate" title={field.displayValue}>
                      {field.displayValue}
                    </span>
                    <Input
                      className="flex-1 h-8 text-sm"
                      placeholder="Ergänzung..."
                      value={decorateForm[field.key] || ''}
                      onChange={(e) => setDecorateForm(prev => {
                        const next = { ...prev };
                        if (e.target.value) next[field.key] = e.target.value;
                        else delete next[field.key];
                        return next;
                      })}
                      data-testid={`decoration-input-${field.key}`}
                    />
                  </div>
                ))}
              </div>
            )}
          </div>

          {Object.keys(decorateForm).length > 0 && (
            <div className="bg-purple-50 border border-purple-200 rounded-lg p-3">
              <p className="text-xs font-medium text-purple-700 mb-1">Vorschau:</p>
              {Object.entries(decorateForm).map(([key, val]) => {
                const field = decoratableFields.find(f => f.key === key);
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
              <Button variant="outline" onClick={resetDecoration} disabled={savingDecoration}
                className="text-red-600 border-red-300 hover:bg-red-50">
                Schmückung zurücksetzen
              </Button>
            )}
          </div>
          <div className="flex gap-2">
            <Button variant="ghost" onClick={onClose}>Abbrechen</Button>
            <Button onClick={saveDecoration} disabled={savingDecoration || Object.keys(decorateForm).length === 0 || !decorationName.trim()}
              className="bg-purple-600 hover:bg-purple-700">
              <Sparkles className="h-4 w-4 mr-2" />
              {savingDecoration ? 'Speichern...' : 'Schmückung speichern'}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default DecorateArticleModal;
