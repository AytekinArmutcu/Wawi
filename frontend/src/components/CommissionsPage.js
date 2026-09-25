import React, { useState } from 'react';
import { Plus, Users, Search, Calculator, TrendingUp } from 'lucide-react';
import { useConfirm } from '../hooks/useConfirm';
import { useToast } from '../hooks/use-toast';
import { useCommissions } from './commissions/useCommissions';
import { PartnersTable } from './commissions/PartnersTable';
import { CommissionsListTab } from './commissions/CommissionsListTab';
import { PartnerModal } from './commissions/PartnerModal';
import { CommissionModal } from './commissions/CommissionModal';
import { ReportModal } from './commissions/ReportModal';

const todayISO = () => new Date().toISOString().split('T')[0];
const monthStartISO = () => todayISO().replace(/-\d{2}$/, '-01');

const CommissionsPage = ({ apiClient }) => {
  const confirm = useConfirm();
  const { toast } = useToast();
  const state = useCommissions(apiClient, confirm);
  const {
    commissionPartners, commissions, invoices, loading,
    savePartner, deletePartner, createCommission,
    getCustomerName, getInvoiceNumber, generateReport, INITIAL_PARTNER,
  } = state;

  const [activeTab, setActiveTab] = useState('partners');
  const [searchTerm, setSearchTerm] = useState('');
  const [filterMonth, setFilterMonth] = useState('');
  const [filterMonthTo, setFilterMonthTo] = useState('');
  const [filterPartner, setFilterPartner] = useState('');

  const [showPartnerModal, setShowPartnerModal] = useState(false);
  const [showCommissionModal, setShowCommissionModal] = useState(false);
  const [showReportModal, setShowReportModal] = useState(false);
  const [editingPartner, setEditingPartner] = useState(null);
  const [partnerData, setPartnerData] = useState(INITIAL_PARTNER);
  const [commissionData, setCommissionData] = useState({ partner_id: '', invoice_id: '', commission_rate: '' });
  const [selectedPartnerForReport, setSelectedPartnerForReport] = useState(null);
  const [reportData, setReportData] = useState(null);
  const [reportPeriod, setReportPeriod] = useState({ start: monthStartISO(), end: todayISO() });

  const resetPartnerForm = () => {
    setPartnerData(INITIAL_PARTNER);
    setEditingPartner(null);
    setShowPartnerModal(false);
  };
  const resetCommissionForm = () => {
    setCommissionData({ partner_id: '', invoice_id: '', commission_rate: '' });
    setShowCommissionModal(false);
  };

  const handlePartnerSubmit = async () => {
    try {
      await savePartner(partnerData, editingPartner?.id);
      resetPartnerForm();
    } catch (err) {
      console.error('Fehler beim Speichern des Partners:', err);
    }
  };

  const handleCommissionSubmit = async () => {
    try {
      await createCommission(commissionData);
      resetCommissionForm();
    } catch (err) {
      console.error('Fehler beim Erstellen der Provision:', err);
      toast({ title: 'Provision nicht angelegt',
              description: err.response?.data?.detail
                || 'Möglicherweise existiert bereits eine Provision für diese Rechnung.',
              variant: 'destructive' });
    }
  };

  const handleEditPartner = (partner) => {
    setPartnerData({
      name: partner.name || '',
      company: partner.company || '',
      street: partner.street || '',
      house_number: partner.house_number || '',
      postal_code: partner.postal_code || '',
      city: partner.city || '',
      vat_id: partner.vat_id || '',
      email: partner.email || '',
      phone: partner.phone || '',
      commission_type: 'percentage',
      commission_rate_new: partner.commission_rate_new ?? 3,
      commission_rate_existing: partner.commission_rate_existing ?? 1,
      is_active: partner.is_active,
    });
    setEditingPartner(partner);
    setShowPartnerModal(true);
  };

  const handleGenerateReport = async (partner) => {
    try {
      const data = await generateReport(partner.id, reportPeriod);
      setReportData(data);
      setSelectedPartnerForReport(partner);
      setShowReportModal(true);
    } catch (err) {
      console.error('Fehler beim Generieren des Reports:', err);
    }
  };

  const handleDeletePartner = async (id) => {
    try {
      const ergebnis = await deletePartner(id);
      if (!ergebnis) return;
      toast({ title: ergebnis.art === 'geloescht' ? 'Partner gelöscht' : 'Partner gesperrt',
              description: ergebnis.meldung });
    } catch (err) {
      toast({ title: 'Fehler beim Löschen',
              description: err.response?.data?.detail || 'Nur Admins können Partner löschen',
              variant: 'destructive' });
    }
  };

  // Gesperrte Partner stehen nur noch hinter ihren alten Provisionen.
  const filteredPartners = commissionPartners.filter((p) => !p.geloescht_am).filter((p) =>
    p.name.toLowerCase().includes(searchTerm.toLowerCase())
    || (p.company && p.company.toLowerCase().includes(searchTerm.toLowerCase()))
    || (p.email && p.email.toLowerCase().includes(searchTerm.toLowerCase()))
  );

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary" />
      </div>
    );
  }

  return (
    <div className="space-y-6" data-testid="commissions-page">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900" data-testid="commissions-title">Provisionsliste</h1>
          <p className="text-gray-600">Vertriebspartner und Provisionen verwalten</p>
        </div>
        <div className="flex space-x-2">
          <button onClick={() => setShowCommissionModal(true)} className="btn btn-secondary" data-testid="create-commission-btn">
            <TrendingUp className="h-4 w-4" /> Provision erstellen
          </button>
          <button onClick={() => setShowPartnerModal(true)} className="btn btn-primary" data-testid="create-partner-btn">
            <Plus className="h-4 w-4" /> Neuer Vertriebler
          </button>
        </div>
      </div>

      <div className="card">
        <div className="card-body p-0">
          <div className="flex border-b border-gray-200">
            <button
              onClick={() => setActiveTab('partners')}
              className={`px-6 py-3 font-medium text-sm ${activeTab === 'partners' ? 'border-b-2 border-primary text-primary bg-blue-50' : 'text-gray-500 hover:text-gray-700'}`}
              data-testid="tab-partners"
            >
              <Users className="inline h-4 w-4 mr-2" /> Vertriebspartner
            </button>
            <button
              onClick={() => setActiveTab('commissions')}
              className={`px-6 py-3 font-medium text-sm ${activeTab === 'commissions' ? 'border-b-2 border-primary text-primary bg-blue-50' : 'text-gray-500 hover:text-gray-700'}`}
              data-testid="tab-commissions"
            >
              <Calculator className="inline h-4 w-4 mr-2" /> Provisionen
            </button>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-body">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 h-4 w-4 text-gray-400" />
            <input
              type="text"
              placeholder={activeTab === 'partners' ? 'Partner suchen...' : 'Provisionen suchen...'}
              className="form-input pl-10"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              data-testid="commission-search"
            />
          </div>
        </div>
      </div>

      {activeTab === 'partners' ? (
        <PartnersTable
          partners={filteredPartners}
          onEdit={handleEditPartner}
          onDelete={handleDeletePartner}
          onReport={handleGenerateReport}
        />
      ) : (
        <CommissionsListTab
          commissions={commissions}
          commissionPartners={commissionPartners}
          filterMonth={filterMonth} setFilterMonth={setFilterMonth}
          filterMonthTo={filterMonthTo} setFilterMonthTo={setFilterMonthTo}
          filterPartner={filterPartner} setFilterPartner={setFilterPartner}
          getCustomerName={getCustomerName}
          getInvoiceNumber={getInvoiceNumber}
        />
      )}

      <PartnerModal
        show={showPartnerModal}
        onClose={resetPartnerForm}
        onSubmit={handlePartnerSubmit}
        partnerData={partnerData}
        setPartnerData={setPartnerData}
        editing={!!editingPartner}
      />
      <CommissionModal
        show={showCommissionModal}
        onClose={resetCommissionForm}
        onSubmit={handleCommissionSubmit}
        commissionData={commissionData}
        setCommissionData={setCommissionData}
        commissionPartners={commissionPartners}
        invoices={invoices}
        getCustomerName={getCustomerName}
      />
      <ReportModal
        show={showReportModal}
        onClose={() => setShowReportModal(false)}
        reportData={reportData}
        partner={selectedPartnerForReport}
        reportPeriod={reportPeriod}
        setReportPeriod={setReportPeriod}
        onRefresh={() => handleGenerateReport(selectedPartnerForReport)}
      />
    </div>
  );
};

export default CommissionsPage;
