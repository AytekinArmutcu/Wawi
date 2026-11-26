import { masseText } from '../../shared/masse';
import React from 'react';
import { X, Save } from 'lucide-react';
import { Button } from '../../../components/ui/button';

const InquirySaveVariantModal = ({ show, isOpen, onClose, onSave, position }) => {
  if (!(show || isOpen)) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={onClose}>
      <div className="bg-white rounded-xl shadow-xl w-full max-w-sm mx-4" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between px-5 py-4 border-b">
          <h3 className="font-semibold text-gray-900">Als Artikel speichern</h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600">
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="px-5 py-4 space-y-3">
          <p className="text-sm text-gray-600">
            Die aktuelle Konfiguration wird als neuer Artikel gespeichert.
            Eine eindeutige 7-stellige Artikelnummer wird automatisch vergeben.
          </p>
          {position && (
            <div className="bg-gray-50 rounded-lg p-3 text-sm">
              <p className="font-medium text-gray-700">{position.article_name || 'Produkt'}</p>
              {masseText(position.width, position.length) && (
                <p className="text-gray-500">{masseText(position.width, position.length)}</p>
              )}
            </div>
          )}
        </div>
        <div className="flex justify-end gap-2 px-5 py-3 border-t bg-gray-50 rounded-b-xl">
          <Button variant="outline" size="sm" onClick={onClose} data-testid="save-variant-cancel">
            Abbrechen
          </Button>
          <Button size="sm" onClick={onSave} data-testid="save-variant-confirm">
            <Save className="h-3.5 w-3.5 mr-1.5" />
            Artikel speichern
          </Button>
        </div>
      </div>
    </div>
  );
};

export default InquirySaveVariantModal;
