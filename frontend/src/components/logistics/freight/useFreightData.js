import { useCallback, useEffect, useState } from 'react';
import apiClient from '../../../utils/apiClient';

export function useFreightData(toast) {
  const [freightList, setFreightList] = useState([]);
  const [pendingItems, setPendingItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadingPending, setLoadingPending] = useState(true);
  const [companySettings, setCompanySettings] = useState(null);

  const loadFreight = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiClient.get('/registered-freight');
      setFreightList(res.data || []);
    } catch {
      setFreightList([]);
    }
    setLoading(false);
  }, []);

  const loadPendingItems = useCallback(async () => {
    setLoadingPending(true);
    try {
      const res = await apiClient.get('/packing-items/ready-for-freight');
      setPendingItems(res.data || []);
    } catch {
      setPendingItems([]);
    }
    setLoadingPending(false);
  }, []);

  const loadCompanySettings = useCallback(async () => {
    try {
      const res = await apiClient.get('/company-settings');
      setCompanySettings(res.data);
    } catch {
      setCompanySettings(null);
    }
  }, []);

  useEffect(() => {
    loadFreight();
    loadPendingItems();
    loadCompanySettings();
  }, [loadFreight, loadPendingItems, loadCompanySettings]);

  const deleteFreight = async (id) => {
    try {
      await apiClient.delete(`/registered-freight/${id}`);
      toast({ title: 'Gelöscht' });
      loadFreight();
    } catch {
      toast({ title: 'Fehler', variant: 'destructive' });
    }
  };

  const sendFreightToWarehouse = async (freightId) => {
    try {
      await apiClient.post(`/registered-freight/${freightId}/send-to-warehouse`);
      toast({ title: 'Gesendet', description: 'Fracht an Warenausgang gesendet' });
      loadFreight();
    } catch (err) {
      toast({ title: 'Fehler', description: err?.response?.data?.detail || 'Senden fehlgeschlagen', variant: 'destructive' });
    }
  };

  const uploadDocument = async (freightId, file, docType) => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('doc_type', docType);
    try {
      await apiClient.post(`/registered-freight/${freightId}/upload-document`, formData, { headers: { 'Content-Type': 'multipart/form-data' } });
      toast({ title: 'Hochgeladen', description: file.name });
      loadFreight();
    } catch {
      toast({ title: 'Fehler', variant: 'destructive' });
    }
  };

  const deleteDocument = async (freightId, docId) => {
    try {
      await apiClient.delete(`/registered-freight/${freightId}/documents/${docId}`);
      toast({ title: 'Gelöscht' });
      loadFreight();
    } catch {
      toast({ title: 'Fehler', variant: 'destructive' });
    }
  };

  const downloadDocument = async (freightId, doc) => {
    try {
      const res = await apiClient.get(`/registered-freight/${freightId}/documents/${doc.id}/download`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement('a');
      a.href = url;
      a.download = doc.filename;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch {
      toast({ title: 'Fehler', variant: 'destructive' });
    }
  };

  const downloadDeliveryNotePdf = async (noteId, freight) => {
    try {
      if (freight?.has_customer_delivery_note) {
        const custDoc = (freight.documents || []).find((d) => d.doc_type === 'customer_delivery_note');
        if (custDoc) {
          const res = await apiClient.get(`/registered-freight/${freight.id}/documents/${custDoc.id}/download`, { responseType: 'blob' });
          window.open(window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' })), '_blank');
          return;
        }
      }
      const res = await apiClient.get(`/delivery-notes/${noteId}/pdf`, { responseType: 'blob' });
      window.open(window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' })), '_blank');
    } catch {
      toast({ title: 'Fehler', variant: 'destructive' });
    }
  };

  return {
    freightList, pendingItems, loading, loadingPending, companySettings,
    loadFreight, loadPendingItems,
    deleteFreight, sendFreightToWarehouse,
    uploadDocument, deleteDocument, downloadDocument, downloadDeliveryNotePdf,
  };
}
