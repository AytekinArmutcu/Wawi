import React, { useState } from 'react';
import { ArrowDownToLine, PackageCheck, Truck } from 'lucide-react';
import WarenEingangTab from './warehouse/WarenEingangTab';
import VerpackungTab from './warehouse/VerpackungTab';
import WarenAusgangTab from './warehouse/WarenAusgangTab';

const TABS = [
  { key: 'incoming', label: 'Wareneingang', icon: ArrowDownToLine },
  { key: 'packing', label: 'Kommissionierung', icon: PackageCheck },
  { key: 'outgoing', label: 'Warenausgang', icon: Truck },
];

const StockPage = ({ apiClient }) => {
  const [activeTab, setActiveTab] = useState('incoming');

  return (
    <div className="p-6 space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-gray-900" data-testid="stock-page-title">Lager</h1>
        <p className="text-sm text-gray-500 mt-0.5">Wareneingang, Kommissionierung & Warenausgang</p>
      </div>

      {/* Tab Navigation */}
      <div className="border-b border-gray-200">
        <nav className="reiterleiste gap-6" data-testid="stock-tabs">
          {TABS.map(tab => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                className={`flex items-center gap-2 pb-3 px-1 text-sm font-medium border-b-2 transition-colors ${
                  isActive
                    ? 'border-[#86154B] text-[#86154B]'
                    : 'border-transparent text-gray-400 hover:text-gray-600 hover:border-gray-300'
                }`}
                onClick={() => setActiveTab(tab.key)}
                data-testid={`stock-tab-${tab.key}`}
              >
                <Icon className="h-4 w-4" />
                {tab.label}
              </button>
            );
          })}
        </nav>
      </div>

      {/* Tab Content */}
      {activeTab === 'incoming' && <WarenEingangTab apiClient={apiClient} />}
      {activeTab === 'packing' && <VerpackungTab apiClient={apiClient} />}
      {activeTab === 'outgoing' && <WarenAusgangTab apiClient={apiClient} />}
    </div>
  );
};

export default StockPage;
