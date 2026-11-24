import React, { useState, useEffect } from 'react';
import { Send, FileText, CheckCircle, AlertCircle, FileSpreadsheet } from 'lucide-react';
import { useToast } from '../hooks/use-toast';
import OutgoingInvoicesTab from './accounting/OutgoingInvoicesTab';
import IncomingInvoicesTab from './accounting/IncomingInvoicesTab';
import CreditNotesTab from './accounting/CreditNotesTab';
import DunningTab from './accounting/DunningTab';
import DatevExportTab from './accounting/DatevExportTab';
import { ladefehler } from '../utils/ladefehler';
import { useKundenAuswahl } from './shared/useKundenAuswahl';

const AccountingPage = ({ apiClient }) => {
  const { toast } = useToast();
  const [activeTab, setActiveTab] = useState('outgoing');
  // Schlanke, vollständige Kundenauswahl für das Rechnungsformular (seit
  // 2026-11-24). Die Namen in den Listen kommen vom Server (`customer_name`).
  const { kunden: customers } = useKundenAuswahl(apiClient, toast);
  const [suppliers, setSuppliers] = useState([]);
  const [articles, setArticles] = useState([]);
  const [productSettings, setProductSettings] = useState(null);
  const [deliveryNotes, setDeliveryNotes] = useState([]);
  const [orderConfirmations, setOrderConfirmations] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchSharedData = async () => {
      try {
        const [suppliersRes, articlesRes, psRes, dnRes, ocRes] = await Promise.all([
          apiClient.get('/suppliers'),
          apiClient.get('/articles'),
          apiClient.get('/product-settings').catch(ladefehler(toast, 'Produkteinstellungen', { data: null })),
          apiClient.get('/delivery-notes'),
          apiClient.get('/order-confirmations'),
        ]);
        setSuppliers(suppliersRes.data);
        setArticles(articlesRes.data || []);
        if (psRes.data) setProductSettings(psRes.data);
        const dnData = dnRes.data;
        setDeliveryNotes(Array.isArray(dnData) ? dnData : (dnData?.items || dnData?.delivery_notes || []));
        setOrderConfirmations(Array.isArray(ocRes.data) ? ocRes.data : []);
      } catch (error) {
        console.error('Fehler beim Laden der Daten:', error);
      } finally {
        setLoading(false);
      }
    };
    fetchSharedData();
  }, [apiClient]);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
      </div>
    );
  }

  const tabs = [
    { key: 'outgoing', label: 'Ausgangsrechnungen', icon: Send },
    { key: 'incoming', label: 'Eingangsrechnungen', icon: FileText },
    { key: 'credit_notes', label: 'Rechnungskorrekturen', icon: CheckCircle },
    { key: 'dunning', label: 'Mahnwesen', icon: AlertCircle },
    { key: 'datev', label: 'DATEV-Export', icon: FileSpreadsheet },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Buchhaltung</h1>
        <p className="text-gray-600">Verwalten Sie Ihre Rechnungen</p>
      </div>

      {/* Tabs */}
      <div className="card">
        <div className="card-body p-0">
          <div className="flex border-b border-gray-200">
            {tabs.map(({ key, label, icon: Icon }) => (
              <button key={key} onClick={() => setActiveTab(key)}
                className={`px-6 py-3 font-medium text-sm ${activeTab === key ? 'border-b-2 border-primary text-primary bg-blue-50' : 'text-gray-500 hover:text-gray-700'}`}
                data-testid={`tab-${key}`}>
                <Icon className="inline h-4 w-4 mr-2" />
                {label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Tab Content */}
      {activeTab === 'outgoing' && (
        <OutgoingInvoicesTab apiClient={apiClient} toast={toast}
          customers={customers} suppliers={suppliers} articles={articles}
          productSettings={productSettings} deliveryNotes={deliveryNotes}
          orderConfirmations={orderConfirmations} />
      )}
      {activeTab === 'incoming' && (
        <div className="card"><div className="card-body"><IncomingInvoicesTab toast={toast} suppliers={suppliers} /></div></div>
      )}
      {activeTab === 'credit_notes' && (
        <CreditNotesTab apiClient={apiClient} toast={toast} />
      )}
      {activeTab === 'dunning' && (
        <DunningTab apiClient={apiClient} toast={toast} />
      )}
      {activeTab === 'datev' && (
        <DatevExportTab toast={toast} />
      )}
    </div>
  );
};

export default AccountingPage;
