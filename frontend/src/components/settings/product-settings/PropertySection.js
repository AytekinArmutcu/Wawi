import React from 'react';
import { Plus, Trash2, ChevronDown } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';

const PropertySection = ({
  title, settingsKey, items, newItem, setNewItem, placeholder, showDensity, showClicheMultiplier,
  openSections, setOpenSections, expandedTranslations, setExpandedTranslations,
  addItem, toggleItem, removeItem, updateItemInline, saveSettings
}) => (
  <div className="card">
    <div className="card-header flex items-center justify-between cursor-pointer select-none hover:bg-gray-50 transition-colors"
      onClick={() => setOpenSections(prev => ({ ...prev, [title]: !prev[title] }))}>
      <h3 className="card-title">{title} <span className="text-sm font-normal text-gray-400">({items.filter(i => i.is_active !== false).length})</span></h3>
      <ChevronDown className={`h-5 w-5 text-gray-400 transition-transform duration-200 ${openSections[title] ? 'rotate-180' : ''}`} />
    </div>
    {openSections[title] && (
      <div className="card-body space-y-4">
        <div className="grid grid-cols-1 gap-3">
          {items.map((item, index) => {
            const itemKey = `${title}-${index}`;
            const isExpanded = expandedTranslations[itemKey];
            return (
              <div key={index} className={`border rounded p-3 ${!item.is_active ? 'bg-gray-100 opacity-50' : ''}`}>
                <div className="flex items-center justify-between mb-2">
                  <div className="flex-1">
                    <p className="font-medium">{item.label}</p>
                    {!item.is_active && <span className="text-xs text-red-500">Deaktiviert</span>}
                  </div>
                  {/* Zahlenfelder speichern erst onBlur: updateItemInline ändert nur
                      den lokalen State, ohne das würde ein getippter Wert beim
                      Wegnavigieren verloren gehen. */}
                  {showDensity && (
                    <div className="flex items-center gap-1 mr-4">
                      <label className="text-xs text-gray-500">Dichte:</label>
                      <Input type="number" step="0.001" className="w-20 h-7 text-sm text-center"
                        value={item.density || ''}
                        onChange={(e) => updateItemInline(settingsKey, index, { ...item, density: parseFloat(e.target.value) || null })}
                        onBlur={() => saveSettings({})}
                        data-testid={`density-${settingsKey}-${index}`} />
                    </div>
                  )}
                  {showClicheMultiplier && (
                    <div className="flex items-center gap-1 mr-4">
                      <label className="text-xs text-gray-500" title="Ein Klischee je Farbe – die Klischeekosten pro Farbe am Beleg werden damit multipliziert.">
                        Klischee-Faktor:
                      </label>
                      <Input type="number" step="1" min="1" className="w-16 h-7 text-sm text-center"
                        value={item.cliche_multiplier || ''}
                        placeholder="1"
                        onChange={(e) => updateItemInline(settingsKey, index, { ...item, cliche_multiplier: parseInt(e.target.value, 10) || null })}
                        onBlur={() => saveSettings({})}
                        data-testid={`cliche-multiplier-${index}`} />
                    </div>
                  )}
                  <div className="flex gap-2">
                    <button onClick={() => setExpandedTranslations({ ...expandedTranslations, [itemKey]: !isExpanded })}
                      className="text-xs px-2 py-1 rounded bg-blue-100 text-blue-800 hover:bg-blue-200">
                      {isExpanded ? '▲' : '▼'} Übersetzungen
                    </button>
                    <button onClick={() => toggleItem(settingsKey, index)}
                      className={`text-xs px-2 py-1 rounded ${item.is_active ? 'bg-yellow-100 text-yellow-800' : 'bg-green-100 text-green-800'}`}>
                      {item.is_active ? 'Deaktivieren' : 'Aktivieren'}
                    </button>
                    <button onClick={() => removeItem(settingsKey, index)} className="text-red-500 hover:text-red-700">
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
                {isExpanded && (
                  <div className="mt-3 p-3 bg-gray-50 rounded space-y-3">
                    <p className="text-xs font-semibold text-gray-700 mb-2">Übersetzungen bearbeiten:</p>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="form-label text-sm">Englisch</label>
                        <Input value={item.translations?.en || ''} className="h-8 text-sm" placeholder="English translation"
                          onChange={(e) => updateItemInline(settingsKey, index, { ...item, translations: { ...item.translations, en: e.target.value } })} />
                      </div>
                      <div>
                        <label className="form-label text-sm">Türkisch</label>
                        <Input value={item.translations?.tr || ''} className="h-8 text-sm" placeholder="Türkçe çeviri"
                          onChange={(e) => updateItemInline(settingsKey, index, { ...item, translations: { ...item.translations, tr: e.target.value } })} />
                      </div>
                    </div>
                    <div>
                      <label className="form-label text-sm">Bezeichnung bearbeiten</label>
                      <Input value={item.label} className="h-8 text-sm" placeholder="Deutsche Bezeichnung"
                        onChange={(e) => updateItemInline(settingsKey, index, { ...item, label: e.target.value })} />
                    </div>
                    <Button size="sm" className="w-full"
                      onClick={async () => { await saveSettings({}); setExpandedTranslations(prev => ({ ...prev, [itemKey]: false })); }}>
                      Änderungen speichern
                    </Button>
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* Add new */}
        <div className="border-t pt-4">
          <h4 className="font-medium mb-3">Neue Option hinzufügen</h4>
          <div className="space-y-3">
            <div>
              <label className="form-label text-sm">Deutsch (Hauptbezeichnung)</label>
              <Input placeholder={placeholder} value={newItem.label} onChange={(e) => setNewItem(settingsKey, { ...newItem, label: e.target.value })} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="form-label text-sm">Englisch</label>
                <Input placeholder="English translation" value={newItem.label_en} onChange={(e) => setNewItem(settingsKey, { ...newItem, label_en: e.target.value })} />
              </div>
              <div>
                <label className="form-label text-sm">Türkisch</label>
                <Input placeholder="Türkçe çeviri" value={newItem.label_tr} onChange={(e) => setNewItem(settingsKey, { ...newItem, label_tr: e.target.value })} />
              </div>
            </div>
            <Button onClick={() => addItem(settingsKey)} className="w-full">
              <Plus className="h-4 w-4 mr-2" />Hinzufügen
            </Button>
          </div>
          <p className="text-xs text-gray-500 mt-2">Der technische Wert wird automatisch aus der deutschen Bezeichnung generiert.</p>
        </div>
      </div>
    )}
  </div>
);

export default PropertySection;
