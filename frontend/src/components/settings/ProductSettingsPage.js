import React, { useState } from 'react';
import { useToast } from '../../hooks/use-toast';
import useProductSettings, { PROPERTY_CATEGORIES } from './product-settings/useProductSettings';
import PropertySection from './product-settings/PropertySection';
import ProductTemplatesPage from './ProductTemplatesPage';

const ProductSettingsPage = ({ apiClient }) => {
  const { toast } = useToast();
  const ps = useProductSettings({ apiClient, toast });
  const [activeTab, setActiveTab] = useState('properties');

  if (ps.loading) {
    return <div className="flex items-center justify-center h-64"><div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div></div>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Produkteinstellungen</h1>
        <p className="text-gray-600">Globale Produkteigenschaften und Produkt-Templates verwalten</p>
      </div>

      {/* Tabs */}
      <div className="border-b border-gray-200">
        <nav className="-mb-px reiterleiste space-x-8">
          {[
            { id: 'properties', name: 'Eigenschaften' },
            { id: 'templates', name: 'Produkt-Templates' },
          ].map(tab => (
            <button key={tab.id} onClick={() => setActiveTab(tab.id)}
              className={`py-2 px-1 border-b-2 font-medium text-sm transition-colors ${
                activeTab === tab.id ? 'border-primary text-primary' : 'border-transparent text-gray-500 hover:text-gray-700'
              }`}
              data-testid={`product-settings-tab-${tab.id}`}>
              {tab.name}
            </button>
          ))}
        </nav>
      </div>

      {/* Properties Tab */}
      {activeTab === 'properties' && (
        <div className="space-y-6">
          {PROPERTY_CATEGORIES.map(cat => (
            <PropertySection key={cat.key}
              title={cat.title} settingsKey={cat.key}
              items={ps.getItems(cat.key)} newItem={ps.newItems[cat.key]}
              setNewItem={ps.setNewItem} placeholder={cat.placeholder}
              showDensity={cat.showDensity} showClicheMultiplier={cat.showClicheMultiplier}
              openSections={ps.openSections} setOpenSections={ps.setOpenSections}
              expandedTranslations={ps.expandedTranslations} setExpandedTranslations={ps.setExpandedTranslations}
              addItem={ps.addItem} toggleItem={ps.toggleItem}
              removeItem={ps.removeItem} updateItemInline={ps.updateItemInline}
              saveSettings={ps.saveSettings} />
          ))}
          <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
            <p className="text-sm text-blue-800">
              <strong>Hinweis:</strong> Produktname-Übersetzungen (Englisch / Türkisch) werden direkt in den Stammdaten des jeweiligen Produkts unter <strong>„Grundinformationen"</strong> gepflegt.
              Weitere Produkteigenschaften (Bündelung, Verpackung, Inlay, Druckmotive, Stanzung etc.) werden dynamisch über den Reiter <strong>Produkt-Templates</strong> verwaltet.
            </p>
          </div>
        </div>
      )}

      {/* Product Templates Tab */}
      {activeTab === 'templates' && (
        <ProductTemplatesPage apiClient={apiClient} embedded />
      )}
    </div>
  );
};

export default ProductSettingsPage;
