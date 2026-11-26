import React, { useState, useMemo } from 'react';
import { Truck } from 'lucide-react';
import apiClient from '../../utils/apiClient';
import TransportCalculatorModal from '../sales/quote/TransportCalculatorModal';
import { useConfirm } from '../../hooks/useConfirm';
import { gemischteFrachtFrage } from './freight/gemischteKunden';

import {
  EURO_PALLET_HEIGHT,
  INITIAL_FREIGHT_FORM,
  mapCarrierFromProvider,
  mapCountry,
  PROVIDER_NAME_MAP,
} from './freight/constants';
import { useFreightData } from './freight/useFreightData';
import { FreightBadgeFilters } from './freight/FreightBadgeFilters';
import { PendingFreightList } from './freight/PendingFreightList';
import { RegisteredFreightList } from './freight/RegisteredFreightList';
import { FreightFormModal } from './freight/FreightFormModal';

const FreightTab = ({ toast }) => {
  const confirm = useConfirm();
  const {
    freightList, pendingItems, loading, loadingPending, companySettings,
    loadFreight, loadPendingItems,
    deleteFreight, uploadDocument, deleteDocument, downloadDocument, downloadDeliveryNotePdf,
  } = useFreightData(toast);

  // Filter / search
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState(null);
  const [expandedIds, setExpandedIds] = useState(new Set());

  // Form modal
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(INITIAL_FREIGHT_FORM);
  const [prefillItemIds, setPrefillItemIds] = useState([]);
  const [customerDeliveryAddresses, setCustomerDeliveryAddresses] = useState([]);
  const [uploadDeliveryNote, setUploadDeliveryNote] = useState(false);
  const [deliveryNoteFile, setDeliveryNoteFile] = useState(null);

  // Calculator
  const [showCalculator, setShowCalculator] = useState(false);
  const [calcPrefill, setCalcPrefill] = useState(null);
  const [calcFreightId, setCalcFreightId] = useState(null);
  const [calcPendingItems, setCalcPendingItems] = useState(null);
  const [lastCalcSelection, setLastCalcSelection] = useState(null);

  const resetForm = () => {
    setForm(INITIAL_FREIGHT_FORM);
    setEditingId(null);
    setPrefillItemIds([]);
    setUploadDeliveryNote(false);
    setDeliveryNoteFile(null);
    setCustomerDeliveryAddresses([]);
  };

  const closeModal = () => { setShowCreateModal(false); resetForm(); };

  const toggleExpand = (id) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  };

  // Register pending items as freight — prefill form with delivery address, transport data, weight etc.
  const registerFromPending = async (packingItems) => {
    const first = packingItems[0] || {};
    const hasEuro = packingItems.some((i) => i.palette_type === 'euro');
    let totalHeight = packingItems.reduce((s, i) => s + (parseFloat(i.palette_height) || 0), 0);
    let totalWeight = packingItems.reduce((s, i) => s + (parseFloat(i.weight_kg) || 0), 0);
    const width = parseFloat(first.palette_width) || 0;
    const length = parseFloat(first.palette_length) || 0;
    if (hasEuro) totalHeight += EURO_PALLET_HEIGHT;

    let deliveryAddr = '', deliveryCity = '', deliveryZip = '', deliveryCountry = 'Deutschland';
    let allDeliveryAddresses = [];
    if (first.customer_id) {
      try {
        const res = await apiClient.get(`/customers/${first.customer_id}`);
        const cust = res.data;
        allDeliveryAddresses = (cust.delivery_addresses || []);
        const addr = allDeliveryAddresses.find((a) => a.is_default) || allDeliveryAddresses[0] || cust.billing_address;
        if (addr) {
          deliveryAddr = addr.street || '';
          deliveryCity = addr.city || '';
          deliveryZip = addr.postal_code || '';
          deliveryCountry = addr.country || 'Deutschland';
        }
      } catch { /* ignore */ }
    }
    setCustomerDeliveryAddresses(allDeliveryAddresses);

    const anyAnonymous = packingItems.some((i) => i.is_anonymous);

    // Prefill from order confirmation transport data
    let prefillCarrier = '', prefillPrice = '', prefillTransportCosts = '';
    const orderConfirmationId = first.order_confirmation_id;
    if (orderConfirmationId) {
      try {
        const res = await apiClient.get(`/packing-items/transport-data/${orderConfirmationId}`);
        const td = res.data;
        if (td.transport_costs) prefillTransportCosts = td.transport_costs;
        if (td.subtotal) prefillPrice = Math.round(td.subtotal * 100) / 100;

        if (!totalWeight && td.items && td.items.length > 0) {
          for (const pi of packingItems) {
            const ocItem = td.items.find((oi) => oi.article_id === pi.article_id);
            if (ocItem && ocItem.weight_per_1000) {
              totalWeight += (parseFloat(ocItem.weight_per_1000) * (parseFloat(pi.quantity_packed) || 0)) / 1000000;
            }
          }
          totalWeight = Math.round(totalWeight * 100) / 100;
        }

        if (td.transport_provider) prefillCarrier = mapCarrierFromProvider(td.transport_provider);

        if (!prefillCarrier && td.transport_calculation_data?.combo_selections) {
          const selections = Object.values(td.transport_calculation_data.combo_selections);
          if (selections.length > 0) {
            const sel = selections[0];
            prefillCarrier = PROVIDER_NAME_MAP[sel.baseProvider] || '';
            if (!prefillTransportCosts && sel.finalPrice) prefillTransportCosts = sel.finalPrice;
          }
        }
      } catch { /* ignore - transport data is optional */ }
    }

    // Determine calculator overlap once, before setForm
    let calcOverlapApplies = false;
    if (lastCalcSelection && calcPendingItems) {
      const calcItemIds = new Set(calcPendingItems.map((i) => i.id));
      const packItemIds = new Set(packingItems.map((i) => i.id));
      calcOverlapApplies = [...calcItemIds].some((id) => packItemIds.has(id));
    }

    // Calculator wins over server prefill if there is an overlap
    const finalCarrier = (calcOverlapApplies && lastCalcSelection?.carrier) || prefillCarrier || '';
    const finalTransportCosts = calcOverlapApplies && lastCalcSelection?.cost != null
      ? String(lastCalcSelection.cost)
      : (prefillTransportCosts || '');

    setForm((prev) => ({
      ...prev,
      customer_name: first.customer_name || '',
      customer_id: first.customer_id || '',
      order_number: first.order_number || '',
      order_confirmation_id: first.order_confirmation_id || '',
      pack_type: first.pack_type || 'palette',
      palette_width: width || '',
      palette_length: length || '',
      palette_height: totalHeight || '',
      weight_kg: totalWeight || '',
      content_description: packingItems.map((i) => `${i.article_name || 'Artikel'} (${i.quantity_packed || 0} Stk.)`).join(', '),
      delivery_address: deliveryAddr || '',
      delivery_city: deliveryCity || '',
      delivery_zip: deliveryZip || '',
      delivery_country: deliveryCountry || 'Deutschland',
      anonymize_delivery_note: anyAnonymous,
      carrier: finalCarrier,
      price: prefillPrice || '',
      transport_costs: finalTransportCosts,
    }));

    if (calcOverlapApplies) {
      setLastCalcSelection(null);
      setCalcPendingItems(null);
      if (lastCalcSelection?.carrier && !lastCalcSelection.carrier_matches_pack_type) {
        // Hint user if pack_type / carrier might not align (e.g. DPD for palette)
        const paletteCarriers = ['Raben', 'Hellmann', 'PM Logistics', 'Paul Weidlich'];
        const paketCarriers = ['DPD', 'UPS'];
        const inferredPaket = paketCarriers.includes(lastCalcSelection.carrier);
        const inferredPalette = paletteCarriers.includes(lastCalcSelection.carrier);
        const packType = first.pack_type || 'palette';
        if ((inferredPaket && packType !== 'paket') || (inferredPalette && packType === 'paket')) {
          toast({
            title: 'Hinweis',
            description: `Der Spediteur "${lastCalcSelection.carrier}" passt nicht zum Verpackungstyp "${packType}". Bitte prüfen.`,
            variant: 'destructive',
          });
        }
      }
    }

    setPrefillItemIds(packingItems.map((i) => i.id));
    setShowCreateModal(true);
  };

  const editFreight = (item) => {
    setForm({
      ...INITIAL_FREIGHT_FORM,
      carrier: item.carrier || '',
      pickup_date: item.pickup_date ? item.pickup_date.split('T')[0] : '',
      delivery_address: item.delivery_address || '',
      delivery_city: item.delivery_city || '',
      delivery_zip: item.delivery_zip || '',
      delivery_country: item.delivery_country || 'Deutschland',
      content_description: item.content_description || '',
      pack_type: item.pack_type || 'palette',
      palette_width: item.palette_width || '',
      palette_length: item.palette_length || '',
      palette_height: item.palette_height || '',
      weight_kg: item.weight_kg || '',
      freight_number: item.freight_number || '',
      price: item.price || '',
      transport_costs: item.transport_costs || '',
      customer_name: item.customer_name || '',
      customer_id: item.customer_id || '',
      order_number: item.order_number || '',
      order_confirmation_id: item.order_confirmation_id || '',
      status: item.status || 'angemeldet',
      anonymize_delivery_note: item.anonymize_delivery_note || false,
      anonymous_sender_name: item.anonymous_sender_name || '',
      anonymous_sender_address: item.anonymous_sender_address || '',
      anonymous_sender_zip: item.anonymous_sender_zip || '',
      anonymous_sender_city: item.anonymous_sender_city || '',
      anonymous_sender_country: item.anonymous_sender_country || '',
    });
    setEditingId(item.id);
    setShowCreateModal(true);
  };

  const saveFreight = async () => {
    // Ware mehrerer Kunden: eine Rückfrage, keine Sperre (CLAUDE.md §5.1c).
    if (!editingId) {
      const positionen = pendingItems.filter((i) => prefillItemIds.includes(i.id));
      const frage = gemischteFrachtFrage(positionen,
        { customer_id: form.customer_id, customer_name: form.customer_name });
      if (frage && !(await confirm(frage))) return;
    }
    const payload = {
      ...form,
      palette_width: form.palette_width ? parseFloat(form.palette_width) : null,
      palette_length: form.palette_length ? parseFloat(form.palette_length) : null,
      palette_height: form.palette_height ? parseFloat(form.palette_height) : null,
      weight_kg: form.weight_kg ? parseFloat(form.weight_kg) : null,
      price: form.price ? parseFloat(form.price) : null,
      transport_costs: form.transport_costs ? parseFloat(form.transport_costs) : null,
      pickup_date: form.pickup_date || null,
      packing_item_ids: prefillItemIds,
      customer_id: form.customer_id || null,
      order_confirmation_id: form.order_confirmation_id || null,
      anonymize_delivery_note: form.anonymize_delivery_note,
      anonymous_sender_name: form.anonymize_delivery_note ? form.anonymous_sender_name || null : null,
      anonymous_sender_address: form.anonymize_delivery_note ? form.anonymous_sender_address || null : null,
      anonymous_sender_zip: form.anonymize_delivery_note ? form.anonymous_sender_zip || null : null,
      anonymous_sender_city: form.anonymize_delivery_note ? form.anonymous_sender_city || null : null,
      anonymous_sender_country: form.anonymize_delivery_note ? form.anonymous_sender_country || null : null,
      skip_auto_delivery_note: uploadDeliveryNote && !!deliveryNoteFile,
    };
    try {
      let freightId = editingId;
      if (editingId) {
        await apiClient.put(`/registered-freight/${editingId}`, payload);
        toast({ title: 'Aktualisiert', description: 'Fracht aktualisiert' });
      } else {
        const res = await apiClient.post('/registered-freight', payload);
        freightId = res.data?.id || res.data?.freight?.id;
        toast({ title: 'Erstellt', description: 'Fracht angemeldet' });
      }
      if (uploadDeliveryNote && deliveryNoteFile && freightId) {
        const fd = new FormData();
        fd.append('file', deliveryNoteFile);
        fd.append('doc_type', 'customer_delivery_note');
        try {
          await apiClient.post(`/registered-freight/${freightId}/upload-delivery-note`, fd, {
            headers: { 'Content-Type': 'multipart/form-data' },
          });
        } catch { /* upload is secondary */ }
      }
      loadFreight();
      loadPendingItems();
      closeModal();
    } catch (err) {
      // Der Server lehnt eine Fracht über bereits versendete Ware mit 409 ab
      // und sagt, welche Position es ist (AUDIT.md #64). Ohne die Begründung
      // stand hier nur „Fehler", und niemand wüsste, was zu tun ist.
      const detail = err?.response?.data?.detail;
      toast({
        title: 'Fracht nicht angelegt',
        description: typeof detail === 'string' ? detail : 'Die Fracht konnte nicht gespeichert werden.',
        variant: 'destructive',
      });
      loadPendingItems();
    }
  };

  const handleDeleteFreight = async (id) => {
    if (!(await confirm('Fracht wirklich löschen?'))) return;
    await deleteFreight(id);
  };

  const openCalculatorForFreight = (freight) => {
    setCalcPrefill({
      plz: (freight.delivery_zip || '').substring(0, 2),
      positions: [{
        name: freight.content_description || freight.customer_name || 'Position 1',
        weight: freight.weight_kg ? String(freight.weight_kg) : '',
        value: freight.price ? String(freight.price) : '',
      }],
      country: mapCountry(freight.delivery_country),
    });
    setCalcFreightId(freight.id);
    setShowCalculator(true);
  };

  const openCalculatorForPending = async (items) => {
    const si = items.find((i) => i.shipping_info)?.shipping_info;
    const country = mapCountry(si?.delivery_country);

    let totalWeight = items.reduce((s, i) => s + (parseFloat(i.weight_kg) || 0), 0);
    if (!totalWeight) {
      const ocIds = [...new Set(items.map((i) => i.order_confirmation_id).filter(Boolean))];
      for (const ocId of ocIds) {
        try {
          const res = await apiClient.get(`/packing-items/transport-data/${ocId}`);
          const td = res.data;
          if (td.items) {
            for (const pi of items.filter((i) => i.order_confirmation_id === ocId)) {
              const ocItem = td.items.find((oi) => oi.article_id === pi.article_id);
              if (ocItem && ocItem.weight_per_1000) {
                totalWeight += (parseFloat(ocItem.weight_per_1000) * (parseFloat(pi.quantity_packed) || 0)) / 1000000;
              }
            }
          }
        } catch { /* ignore */ }
      }
      totalWeight = Math.round(totalWeight * 100) / 100;
    }

    const addrStr = si?.delivery_address || '';
    const plzMatch = addrStr.match(/(\d{2})\d{3}/);
    const plz = plzMatch ? plzMatch[1] : '';
    setCalcPrefill({
      plz,
      positions: [{
        name: items.map((i) => `${i.article_name || 'Artikel'} (${i.quantity_packed || 0} Stk.)`).join(', '),
        weight: totalWeight ? String(totalWeight) : '',
        value: '',
      }],
      country,
    });
    setCalcFreightId(null);
    setCalcPendingItems(items);
    setShowCalculator(true);
  };

  const pendingCount = pendingItems.length;
  const registeredCount = freightList.filter((f) => !f.sent_to_warehouse).length;
  const sentCount = freightList.filter((f) => f.sent_to_warehouse).length;

  const filteredFreight = useMemo(() => {
    let list = freightList;
    if (filter === 'registered') list = list.filter((f) => !f.sent_to_warehouse);
    else if (filter === 'sent') list = list.filter((f) => f.sent_to_warehouse);
    if (!search) return list;
    const s = search.toLowerCase();
    return list.filter((f) =>
      (f.carrier || '').toLowerCase().includes(s)
      || (f.customer_name || '').toLowerCase().includes(s)
      || (f.freight_number || '').toLowerCase().includes(s)
      || (f.order_number || '').toLowerCase().includes(s)
    );
  }, [freightList, filter, search]);

  const showPending = !filter || filter === 'pending';
  const showRegistered = !filter || filter === 'registered' || filter === 'sent';

  // Pending groups + ungrouped filtered by search
  const { pendingGroups, pendingUngrouped } = useMemo(() => {
    const groups = {};
    const ungrouped = [];
    pendingItems.forEach((item) => {
      if (item.freight_group_id) {
        if (!groups[item.freight_group_id]) groups[item.freight_group_id] = [];
        groups[item.freight_group_id].push(item);
      } else {
        ungrouped.push(item);
      }
    });
    if (!search) return { pendingGroups: groups, pendingUngrouped: ungrouped };
    const s = search.toLowerCase();
    const matches = (i) => (i.customer_name || '').toLowerCase().includes(s)
      || (i.order_number || '').toLowerCase().includes(s)
      || (i.article_name || '').toLowerCase().includes(s);
    return {
      pendingGroups: Object.fromEntries(Object.entries(groups).filter(([, items]) => items.some(matches))),
      pendingUngrouped: ungrouped.filter(matches),
    };
  }, [pendingItems, search]);

  return (
    <div className="space-y-4">
      <FreightBadgeFilters
        filter={filter} setFilter={setFilter}
        pendingCount={pendingCount} registeredCount={registeredCount} sentCount={sentCount}
        search={search} setSearch={setSearch}
        onCreate={() => { resetForm(); setShowCreateModal(true); }}
      />

      {(loading && loadingPending) ? (
        <div className="text-center py-8 text-gray-500">Laden...</div>
      ) : (pendingCount === 0 && freightList.length === 0) ? (
        <div className="text-center py-12 text-gray-400">
          <Truck className="h-10 w-10 mx-auto mb-2 opacity-50" />
          <p className="text-sm">Keine Frachten vorhanden</p>
        </div>
      ) : (
        <div className="space-y-2">
          {showPending && (Object.keys(pendingGroups).length > 0 || pendingUngrouped.length > 0) && (
            <PendingFreightList
              groups={pendingGroups}
              ungrouped={pendingUngrouped}
              onCalc={openCalculatorForPending}
              onRegister={registerFromPending}
            />
          )}
          {showRegistered && (
            <RegisteredFreightList
              items={filteredFreight}
              expandedIds={expandedIds}
              onToggleExpand={toggleExpand}
              onEdit={editFreight}
              onDelete={handleDeleteFreight}
              onDownloadDeliveryNotePdf={downloadDeliveryNotePdf}
              onUploadDoc={uploadDocument}
              onDeleteDoc={deleteDocument}
              onDownloadDoc={downloadDocument}
              onOpenCalculator={openCalculatorForFreight}
            />
          )}
        </div>
      )}

      <FreightFormModal
        show={showCreateModal}
        onClose={closeModal}
        onSave={saveFreight}
        form={form}
        setForm={setForm}
        editingId={editingId}
        prefillItemIds={prefillItemIds}
        companySettings={companySettings}
        customerDeliveryAddresses={customerDeliveryAddresses}
        uploadDeliveryNote={uploadDeliveryNote}
        setUploadDeliveryNote={setUploadDeliveryNote}
        deliveryNoteFile={deliveryNoteFile}
        setDeliveryNoteFile={setDeliveryNoteFile}
      />

      <TransportCalculatorModal
        show={showCalculator}
        onClose={() => { setShowCalculator(false); setCalcPrefill(null); loadFreight(); }}
        standalone
        apiClient={apiClient}
        toast={toast}
        prefillData={calcPrefill}
        saveEndpoint={calcFreightId ? `/registered-freight/${calcFreightId}` : undefined}
        hideValue
        onSelectTransport={(cost, provider) => {
          const mappedCarrier = mapCarrierFromProvider(provider);
          setLastCalcSelection({ cost, carrier: mappedCarrier, provider });
        }}
      />
    </div>
  );
};

export default FreightTab;
