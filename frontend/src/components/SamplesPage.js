import React, { useMemo, useState } from 'react';
import { FlaskConical, PackageX } from 'lucide-react';
import { useConfirm } from '../hooks/useConfirm';
import { useSamples } from './samples/useSamples';
import SampleFilterBar, { EMPTY_FILTERS, applySampleFilters } from './samples/SampleFilterBar';
import SampleTable from './samples/SampleTable';
import SampleAdjustModal from './samples/SampleAdjustModal';

/**
 * Musterlager (Stammdaten → Muster).
 *
 * Zeigt alle Musterartikel, die im Lager unter „Wareneingang" zurückbehalten
 * wurden. Ein Eintrag je Artikel/Variante; Entnahmen (z. B. Versand an einen
 * Kunden, der offline passiert) werden hier abgebucht.
 */
const SamplesPage = ({ apiClient }) => {
  const confirm = useConfirm();
  const {
    samples, loading, movements, resolveProperty, customerOptions,
    loadMovements, adjustQuantity, updateSample, deleteSample,
  } = useSamples(apiClient);

  const [filters, setFilters] = useState({ ...EMPTY_FILTERS });
  const [stockFilter, setStockFilter] = useState('available'); // 'available' | 'empty' | null
  const [adjustModal, setAdjustModal] = useState({ open: false, sample: null, submitting: false });

  const isAdmin = useMemo(() => {
    try {
      return JSON.parse(localStorage.getItem('user') || '{}').role === 'admin';
    } catch {
      return false;
    }
  }, []);

  const availableCount = samples.filter((s) => (s.quantity || 0) > 0).length;
  const emptyCount = samples.length - availableCount;

  const visibleSamples = useMemo(() => {
    let result = applySampleFilters(samples, filters);
    if (stockFilter === 'available') result = result.filter((s) => (s.quantity || 0) > 0);
    else if (stockFilter === 'empty') result = result.filter((s) => (s.quantity || 0) === 0);
    return result;
  }, [samples, filters, stockFilter]);

  const totalPieces = visibleSamples.reduce((sum, s) => sum + (s.quantity || 0), 0);

  const openAdjust = (sample) => setAdjustModal({ open: true, sample, submitting: false });
  const closeAdjust = () => setAdjustModal({ open: false, sample: null, submitting: false });

  const confirmAdjust = async (payload) => {
    setAdjustModal((prev) => ({ ...prev, submitting: true }));
    const ok = await adjustQuantity(adjustModal.sample.id, payload);
    if (ok) closeAdjust();
    else setAdjustModal((prev) => ({ ...prev, submitting: false }));
  };

  const handleDelete = async (sample) => {
    const confirmed = await confirm({
      title: 'Muster löschen',
      description: `„${sample.article_name || 'Muster'}" mit ${(sample.quantity || 0).toLocaleString('de-DE')} Stk. samt Bewegungshistorie endgültig löschen?`,
      confirmText: 'Löschen',
      destructive: true,
    });
    if (confirmed) await deleteSample(sample.id);
  };

  if (loading) {
    return (
      <div className="flex justify-center items-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900" data-testid="samples-page-title">Muster</h1>
          <p className="text-gray-600">
            Musterartikel aus dem Wareneingang – {visibleSamples.length} Eintrag(e), {totalPieces.toLocaleString('de-DE')} Stk.
          </p>
        </div>
      </div>

      {/* Bestands-Badges */}
      <div className="flex items-center gap-3">
        <button
          className={`rounded-lg px-4 py-2.5 text-sm flex items-center gap-2 cursor-pointer transition-all select-none bg-blue-50 ${stockFilter === 'available' ? 'ring-2 ring-offset-1 ring-gray-900 shadow-sm' : 'hover:shadow-sm'}`}
          onClick={() => setStockFilter((prev) => (prev === 'available' ? null : 'available'))}
          data-testid="sample-filter-available"
        >
          <FlaskConical className="h-4 w-4 text-blue-600" />
          <span className="text-blue-700 font-bold">{availableCount}</span>
          <span className="text-blue-600">Auf Lager</span>
        </button>
        <button
          className={`rounded-lg px-4 py-2.5 text-sm flex items-center gap-2 cursor-pointer transition-all select-none bg-gray-100 ${stockFilter === 'empty' ? 'ring-2 ring-offset-1 ring-gray-900 shadow-sm' : 'hover:shadow-sm'}`}
          onClick={() => setStockFilter((prev) => (prev === 'empty' ? null : 'empty'))}
          data-testid="sample-filter-empty"
        >
          <PackageX className="h-4 w-4 text-gray-500" />
          <span className="text-gray-700 font-bold">{emptyCount}</span>
          <span className="text-gray-600">Aufgebraucht</span>
        </button>
      </div>

      <SampleFilterBar
        samples={samples}
        filters={filters}
        onChange={setFilters}
        resolveProperty={resolveProperty}
      />

      <SampleTable
        samples={visibleSamples}
        movements={movements}
        apiClient={apiClient}
        resolveProperty={resolveProperty}
        isAdmin={isAdmin}
        onAdjust={openAdjust}
        onDelete={handleDelete}
        onSaveMeta={updateSample}
        onExpand={loadMovements}
      />

      <SampleAdjustModal
        open={adjustModal.open}
        onClose={closeAdjust}
        onConfirm={confirmAdjust}
        sample={adjustModal.sample}
        customerOptions={customerOptions}
        submitting={adjustModal.submitting}
      />
    </div>
  );
};

export default SamplesPage;
