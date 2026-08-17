import React, { useState } from 'react';
import { useLocation } from 'react-router-dom';
import { useToast } from '../hooks/use-toast';
import { PackageCheck, Truck, FileText, Warehouse } from 'lucide-react';
import PacklistTab from './logistics/PacklistTab';
import FreightTab from './logistics/FreightTab';
import DeliveryNoteTab from './logistics/DeliveryNoteTab';
import StockTab from './logistics/StockTab';

const tabs = [
  { key: 'packliste', label: 'Pickliste', icon: PackageCheck },
  { key: 'lagerbestand', label: 'Lagerbestand', icon: Warehouse },
  { key: 'fracht', label: 'Fracht', icon: Truck },
  { key: 'lieferschein', label: 'Lieferschein', icon: FileText },
];

const LogistikPage = () => {
  const { toast } = useToast();
  const location = useLocation();
  // Direktsprung von außen, z. B. aus der Dashboard-Kachel „Lagerware kritisch"
  // (`?tab=lagerbestand&critical=1`). Nur der Startwert — danach klickt der
  // Nutzer die Tabs wie gewohnt.
  const params = new URLSearchParams(location.search);
  const initialTab = tabs.some(t => t.key === params.get('tab')) ? params.get('tab') : 'packliste';
  const [activeTab, setActiveTab] = useState(initialTab);

  return (
    <div className="p-6 max-w-[1400px] mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Logistik</h1>
          <p className="text-sm text-gray-500 mt-0.5">Pickliste, Fracht & Lieferscheine</p>
        </div>
      </div>

      {/* Tabs */}
      <div className="border-b mb-6">
        <div className="flex gap-1">
          {tabs.map(tab => (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              data-testid={`logistik-tab-${tab.key}`}
              className={`flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors ${
                activeTab === tab.key
                  ? 'border-[#86154B] text-[#86154B]'
                  : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
              }`}
            >
              <tab.icon className="h-4 w-4" />
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Tab Content */}
      {activeTab === 'packliste' && (
        <PacklistTab toast={toast} />
      )}
      {activeTab === 'fracht' && (
        <FreightTab toast={toast} />
      )}
      {activeTab === 'lieferschein' && (
        <DeliveryNoteTab toast={toast} />
      )}
      {activeTab === 'lagerbestand' && (
        <StockTab toast={toast} initialCriticalOnly={params.get('critical') === '1'} />
      )}
    </div>
  );
};

export default LogistikPage;
