import { useCallback, useEffect, useMemo, useState } from 'react';
import { useToast } from '../../hooks/use-toast';
import { ladefehler } from '../../utils/ladefehler';
import { createPropertyResolver } from '../../utils/propertyResolver';
import { kundenName } from '../../utils/kundenAuswahl';
import { useKundenAuswahl } from '../shared/useKundenAuswahl';

/**
 * Datenzugriff für das Musterlager (Stammdaten → Muster).
 *
 * Die Liste kommt komplett vom Server, Filterung und Suche laufen clientseitig
 * (Hausstil, vgl. StockTab/InquiryListView). Bewegungen werden erst beim
 * Aufklappen einer Zeile nachgeladen und danach gecacht.
 */
export function useSamples(apiClient) {
  const { toast } = useToast();
  const [samples, setSamples] = useState([]);
  // Schlanke, vollständige Kundenauswahl (seit 2026-11-24, CLAUDE.md §5.10).
  const { kunden: customers } = useKundenAuswahl(apiClient, toast);
  const [movements, setMovements] = useState({});
  const [loading, setLoading] = useState(true);
  const [resolveProperty, setResolveProperty] = useState(() => (v) => v);

  const fetchSamples = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiClient.get('/samples');
      setSamples(res.data || []);
    } catch (err) {
      console.error('Fehler beim Laden der Muster:', err);
      setSamples([]);
    } finally {
      setLoading(false);
    }
  }, [apiClient]);

  useEffect(() => { fetchSamples(); }, [fetchSamples]);

  useEffect(() => {
    apiClient.get('/product-settings')
      .then((res) => { if (res.data) setResolveProperty(() => createPropertyResolver(res.data)); })
      .catch(ladefehler(toast, 'Produkteinstellungen'));
  }, [apiClient, toast]);

  const loadMovements = useCallback(async (sampleId, { force = false } = {}) => {
    if (!force && movements[sampleId]) return;
    try {
      const res = await apiClient.get(`/samples/${sampleId}/movements`);
      setMovements((prev) => ({ ...prev, [sampleId]: res.data || [] }));
    } catch {
      setMovements((prev) => ({ ...prev, [sampleId]: [] }));
    }
  }, [apiClient, movements]);

  /** Entnahme / Zubuchung / Korrektur. Gibt true bei Erfolg zurück. */
  const adjustQuantity = async (sampleId, payload) => {
    try {
      await apiClient.post(`/samples/${sampleId}/movements`, payload);
      toast({ title: 'Musterbestand aktualisiert' });
      await fetchSamples();
      await loadMovements(sampleId, { force: true });
      return true;
    } catch (err) {
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Buchung fehlgeschlagen',
        variant: 'destructive',
      });
      return false;
    }
  };

  const updateSample = async (sampleId, payload) => {
    try {
      await apiClient.patch(`/samples/${sampleId}`, payload);
      toast({ title: 'Muster gespeichert' });
      await fetchSamples();
      return true;
    } catch (err) {
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Speichern fehlgeschlagen',
        variant: 'destructive',
      });
      return false;
    }
  };

  /**
   * Zweistufig, die Stufe entscheidet der Server anhand des Bestands:
   * mit Bestand wird ausgebucht („aufgebraucht"), ohne Bestand gelöscht.
   */
  const deleteSample = async (sampleId) => {
    try {
      const res = await apiClient.delete(`/samples/${sampleId}`);
      const usedUp = res.data?.status === 'used_up';
      toast({
        title: usedUp ? 'Muster aufgebraucht' : 'Muster gelöscht',
        description: usedUp ? res.data?.message : undefined,
      });
      await fetchSamples();
      if (usedUp) await loadMovements(sampleId, { force: true });
      return true;
    } catch (err) {
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Löschen fehlgeschlagen',
        variant: 'destructive',
      });
      return false;
    }
  };

  const customerOptions = useMemo(
    () => customers
      .filter((c) => !c.is_internal_warehouse)
      .map((c) => ({
        id: c.id,
        label: kundenName(c),
        customer_number: c.customer_number,
      })),
    [customers],
  );

  return {
    samples, loading, movements, resolveProperty, customerOptions,
    fetchSamples, loadMovements, adjustQuantity, updateSample, deleteSample,
  };
}

export default useSamples;
