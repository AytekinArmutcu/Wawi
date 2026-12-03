import React from 'react';
import { useParams } from 'react-router-dom';
import { Button } from './ui/button';
import { useToast } from '../hooks/use-toast';
import { ArrowLeft, Edit, Save, X, Trash2, FileText, TrendingUp, Sparkles } from 'lucide-react';
import useCustomerDetail from './customer-detail/useCustomerDetail';
import CustomerBasicFields from './customer-detail/CustomerBasicFields';
import CustomerAddressSection from './customer-detail/CustomerAddressSection';
import CustomerContactsSection from './customer-detail/CustomerContactsSection';
import CustomerSettingsSection from './customer-detail/CustomerSettingsSection';
import CustomerDocumentsTab from './customer-detail/CustomerDocumentsTab';
import CustomerProductsTab from './customer-detail/CustomerProductsTab';
import CustomerSalesTab from './customer-detail/CustomerSalesTab';
import AuskunftButton from './shared/AuskunftButton';
import { angemeldeterNutzer, hatRecht } from '../utils/sessionUser';

const TABS = [
  { id: 'details', name: 'Kundendetails', icon: Edit },
  { id: 'documents', name: 'Druckdaten', icon: FileText },
  { id: 'products', name: 'Schmückungen', icon: Sparkles },
  // Umsätze sind Buchhaltungszahlen: der Server verlangt dafür
  // `can_view_accounting` (customers.UMSATZ_RECHT), der Reiter auch.
  { id: 'sales', name: 'Umsätze', icon: TrendingUp, recht: 'can_view_accounting' }
];

const CustomerDetailPage = ({ apiClient }) => {
  const { customerId } = useParams();
  const { toast } = useToast();

  const cd = useCustomerDetail({ customerId, apiClient, toast });

  if (cd.loading && !cd.customer) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-[#86154B] mx-auto"></div>
          <p className="mt-4 text-gray-600">Lade Kundendaten...</p>
        </div>
      </div>
    );
  }

  if (!cd.customer) {
    return <div className="text-center py-8"><p className="text-gray-500">Kunde nicht gefunden</p></div>;
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="seitenkopf">
        <div className="flex items-center space-x-4">
          <Button variant="outline" onClick={() => cd.navigate('/customers')} className="flex items-center">
            <ArrowLeft className="h-4 w-4 mr-2" />Zurück
          </Button>
          <div className="min-w-0">
            <h1 className="text-3xl font-bold">
              {cd.isNewCustomer ? 'Neuer Kunde' : (cd.customer.company || `${cd.customer.first_name} ${cd.customer.last_name}`)}
            </h1>
            {!cd.isNewCustomer && (
              <p className="text-gray-600 flex max-md:flex-wrap items-center gap-2">
                Kundennummer: {cd.customer.customer_number}
                {cd.customer.customer_type === 'interessent' ? (
                  <span className="text-xs px-2 py-0.5 rounded-full bg-amber-100 text-amber-700 font-medium">Interessent</span>
                ) : (
                  <span className="text-xs px-2 py-0.5 rounded-full bg-green-100 text-green-700 font-medium">Kunde</span>
                )}
              </p>
            )}
          </div>
        </div>
        <div className="knopfleiste">
          {cd.editing ? (
            <>
              <Button onClick={() => cd.isNewCustomer ? cd.navigate('/customers') : cd.setEditing(false)} variant="outline">
                <X className="h-4 w-4 mr-2" />Abbrechen
              </Button>
              <Button onClick={cd.saveCustomer} disabled={cd.loading}>
                <Save className="h-4 w-4 mr-2" />Speichern
              </Button>
            </>
          ) : (
            <>
              <Button onClick={() => cd.setEditing(true)} variant="outline">
                <Edit className="h-4 w-4 mr-2" />Bearbeiten
              </Button>
              {!cd.isNewCustomer && (
                <AuskunftButton pfad={`/customers/${customerId}/export`} />
              )}
              <Button onClick={cd.deleteCustomer} variant="destructive">
                <Trash2 className="h-4 w-4 mr-2" />Löschen
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Tabs */}
      {!cd.isNewCustomer && (
        <div className="border-b border-gray-200">
          <nav className="-mb-px reiterleiste space-x-8">
            {TABS.filter((tab) => !tab.recht || hatRecht(angemeldeterNutzer(), tab.recht)).map((tab) => {
              const Icon = tab.icon;
              return (
                <button key={tab.id} onClick={() => cd.setActiveTab(tab.id)}
                  className={`py-2 px-1 border-b-2 font-medium text-sm flex items-center ${
                    cd.activeTab === tab.id
                      ? 'border-[#86154B] text-[#86154B]'
                      : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                  }`}>
                  <Icon className="h-4 w-4 mr-2" />{tab.name}
                </button>
              );
            })}
          </nav>
        </div>
      )}

      {/* Details Tab */}
      {(cd.activeTab === 'details' || cd.isNewCustomer) && (
        <div className="bg-white shadow rounded-lg p-6">
          <CustomerBasicFields editing={cd.editing} editForm={cd.editForm} setEditForm={cd.setEditForm} customer={cd.customer} />
          <CustomerAddressSection editing={cd.editing} editForm={cd.editForm} setEditForm={cd.setEditForm} customer={cd.customer}
            addDeliveryAddress={cd.addDeliveryAddress} updateDeliveryAddress={cd.updateDeliveryAddress} removeDeliveryAddress={cd.removeDeliveryAddress} />
          <CustomerContactsSection editing={cd.editing} editForm={cd.editForm} customer={cd.customer}
            addContact={cd.addContact} updateContact={cd.updateContact} removeContact={cd.removeContact} />
          <CustomerSettingsSection editing={cd.editing} editForm={cd.editForm} setEditForm={cd.setEditForm} customer={cd.customer} apiClient={apiClient} />
        </div>
      )}

      {/* Other Tabs */}
      {cd.activeTab === 'documents' && (
        <CustomerDocumentsTab
          documentsData={cd.documentsData}
          filesData={cd.filesData}
          filesLoading={cd.filesLoading}
          filesQuery={cd.filesQuery}
          setFilesQuery={cd.setFilesQuery}
          filesTypeFilter={cd.filesTypeFilter}
          setFilesTypeFilter={cd.setFilesTypeFilter}
        />
      )}
      {cd.activeTab === 'products' && <CustomerProductsTab decoratedArticles={cd.decoratedArticles} />}
      {cd.activeTab === 'sales' && (
        <CustomerSalesTab salesData={cd.salesData} productsData={cd.productsData}
          fehler={cd.umsatzFehler} onReload={cd.loadUmsatz} />
      )}
    </div>
  );
};

export default CustomerDetailPage;
