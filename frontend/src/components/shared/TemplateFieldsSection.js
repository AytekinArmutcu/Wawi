/**
 * Zeigt das Produkt-Template einer Position an.
 *
 * Template wird automatisch über `articleId` bestimmt (1:1-Bindung). Wechselt
 * der Artikel, lädt der Container (Inquiry-Hook) das neue Template aus und
 * der Template-State wird zurückgesetzt. Diese Komponente ist ein reiner
 * Renderer – keine eigene Auswahl mehr.
 *
 * Props:
 *  - template: das für den Artikel aktive Template (oder null)
 *  - templateValues: object (Werte)
 *  - onChange(newValues)
 *  - loading: bool (während Lookup)
 */
import React from 'react';
import DynamicFormRenderer from './DynamicFormRenderer';
import { Info } from 'lucide-react';

const TemplateFieldsSection = ({ template, templateValues = {}, onChange, loading = false }) => {
  if (loading) {
    return (
      <div className="border-t pt-4 mt-4 text-xs text-gray-500" data-testid="template-section-loading">
        Template wird geladen...
      </div>
    );
  }

  if (!template) {
    return (
      <div className="border-t pt-4 mt-4" data-testid="template-section-empty">
        <div className="flex items-start gap-2 text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded p-2">
          <Info className="h-4 w-4 mt-0.5 flex-shrink-0" />
          <div>
            <p className="font-medium">Kein Produkt-Template für diesen Artikel</p>
            <p className="text-amber-600">Nur Kern-Spezifikation (Material, Maße, Druck, Staffelmengen) möglich. Admin kann in den Einstellungen ein Template anlegen.</p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="border-t pt-4 mt-4" data-testid="template-section">
      <div className="text-xs text-gray-500 mb-2">
        {template.name} (v{template.version})
      </div>
      <div className="p-3 bg-gray-50 border border-gray-200 rounded-lg">
        <DynamicFormRenderer
          template={template}
          values={templateValues || {}}
          onChange={onChange}
        />
      </div>
    </div>
  );
};

export default TemplateFieldsSection;
