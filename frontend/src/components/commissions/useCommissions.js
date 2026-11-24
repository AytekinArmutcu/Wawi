import { useCallback, useEffect, useState } from 'react';

const INITIAL_PARTNER = {
  name: '', company: '', street: '', house_number: '',
  postal_code: '', city: '', vat_id: '',
  email: '', phone: '',
  commission_type: 'percentage',
  commission_rate_new: 3, commission_rate_existing: 1,
  is_active: true,
};

export function useCommissions(apiClient, confirm) {
  const [commissionPartners, setCommissionPartners] = useState([]);
  const [commissions, setCommissions] = useState([]);
  const [invoices, setInvoices] = useState([]);
  const [allInvoices, setAllInvoices] = useState([]);
  const [loading, setLoading] = useState(true);

  const fetchData = useCallback(async () => {
    try {
      const [partnersRes, commissionsRes, invoicesRes] = await Promise.all([
        // Auch gesperrte Partner (AUDIT.md #85): ihre alten Provisionen
        // brauchen den Namen. Zur Wahl stehen sie nicht mehr.
        apiClient.get('/commission-partners', { params: { geloescht: true } }),
        apiClient.get('/commissions'),
        apiClient.get('/invoices'),
      ]);
      setCommissionPartners(partnersRes.data);
      setCommissions(commissionsRes.data);
      const usedInvoiceIds = new Set(commissionsRes.data.map((c) => c.invoice_id));
      setAllInvoices(invoicesRes.data);
      setInvoices(invoicesRes.data.filter((inv) => inv.invoice_type === 'outgoing' && inv.status === 'paid' && !usedInvoiceIds.has(inv.id)));
    } catch (err) {
      console.error('Fehler beim Laden der Daten:', err);
    } finally {
      setLoading(false);
    }
  }, [apiClient]);

  useEffect(() => { fetchData(); }, [fetchData]);

  const savePartner = async (data, editingId) => {
    if (editingId) await apiClient.put(`/commission-partners/${editingId}`, data);
    else await apiClient.post('/commission-partners', data);
    await fetchData();
  };

  /* Was tatsächlich passiert, entscheidet der Server (AUDIT.md #85): ohne
     Provision wird gelöscht, sonst gesperrt. Zurück kommt seine Antwort. */
  const deletePartner = async (id) => {
    if (!(await confirm('Partner wirklich löschen? Hängen Provisionen daran, bleibt der Datensatz gesperrt mit Name und Anschrift bestehen — die Abrechnungen müssen aufbewahrt werden.'))) return null;
    const res = await apiClient.delete(`/commission-partners/${id}`);
    await fetchData();
    return res.data;
  };

  const createCommission = async (data) => {
    const payload = {
      ...data,
      commission_rate: data.commission_rate ? parseFloat(data.commission_rate) : null,
    };
    await apiClient.post('/commissions', payload);
    await fetchData();
  };

  // Der Kundenname kommt vom Server, an Provision und Rechnung
  // (`helpers/kunden.mit_kundennamen`, seit 2026-11-24). Vorher lud die Seite
  // dafür die ganze Kundenliste (höchstens 2.000) und las `company_name`, das
  // es am Kunden nicht gibt: ein Firmenkunde erschien als Person.
  const getCustomerName = (beleg) => beleg?.customer_name || 'Unbekannt';

  const getInvoiceNumber = (invoiceId) => {
    const inv = allInvoices.find((i) => i.id === invoiceId);
    return inv ? inv.invoice_number : 'Unbekannt';
  };

  const generateReport = async (partnerId, period) =>
    (await apiClient.get(`/commissions/report/${partnerId}?period_start=${period.start}&period_end=${period.end}`)).data;

  return {
    commissionPartners, commissions, invoices, loading,
    fetchData, savePartner, deletePartner, createCommission,
    getCustomerName, getInvoiceNumber, generateReport,
    INITIAL_PARTNER,
  };
}
