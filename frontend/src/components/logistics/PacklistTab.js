import { masseText } from '../shared/masse';
import React, { useState, useEffect, useMemo } from 'react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { ChevronDown, ChevronRight, ChevronsUpDown, ChevronUp, Package, FileText, Combine, Search, Download, Save, Flame, PackageCheck, Unlink, EyeOff, Clock, CalendarClock, X, Undo2, FlaskConical, Warehouse, SplitSquareHorizontal } from 'lucide-react';
import apiClient from '../../utils/apiClient';
import { useConfirm } from '../../hooks/useConfirm';
import ScheduledSendModal from './ScheduledSendModal';
import SplitOffModal from './SplitOffModal';
import SampleBookingModal from '../warehouse/SampleBookingModal';
import PacklistBadgeFilters from './PacklistBadgeFilters';
import { openPdfInNewTab } from '../../utils/downloadFile';
import { boxenAnzahlText, boxenText } from '../../utils/boxen';

/** Berechnet aktuelle ISO-Woche und liefert KW-Infos des Items */
const getItemWeekInfo = (item) => {
  const now = new Date();
  const tmp = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  tmp.setDate(tmp.getDate() + 3 - ((tmp.getDay() + 6) % 7));
  const week1 = new Date(tmp.getFullYear(), 0, 4);
  const currentWeek = 1 + Math.round(((tmp - week1) / 86400000 - 3 + ((week1.getDay() + 6) % 7)) / 7);
  const currentYear = tmp.getFullYear();

  const kw = item.delivery_week_customer || item.delivery_week_ab;
  const year = item.delivery_week_customer
    ? (item.delivery_year_customer || currentYear)
    : (item.delivery_year_ab || currentYear);

  let nextWeek = currentWeek + 1;
  let nextYear = currentYear;
  const dec31 = new Date(currentYear, 11, 31);
  const dec31Day = dec31.getDay();
  const maxWeeks = (dec31Day === 4 || (dec31Day === 5 && new Date(currentYear, 1, 29).getMonth() === 1)) ? 53 : 52;
  if (nextWeek > maxWeeks) { nextWeek = 1; nextYear = currentYear + 1; }

  return { kw: kw ? parseInt(kw) : null, year: kw ? parseInt(year) : null, currentWeek, currentYear, nextWeek, nextYear, maxWeeks };
};

/** Prüft ob die Liefer-KW diese Woche oder nächste Woche ist */
const isPackNow = (item) => {
  const { kw, year, currentWeek, currentYear, nextWeek, nextYear } = getItemWeekInfo(item);
  if (!kw) return false;
  return (kw === currentWeek && year === currentYear) || (kw === nextWeek && year === nextYear);
};

/** Prüft ob die Liefer-KW in der Vergangenheit liegt */
const isPastDue = (item) => {
  const { kw, year, currentWeek, currentYear } = getItemWeekInfo(item);
  if (!kw) return false;
  return year < currentYear || (year === currentYear && kw < currentWeek);
};

const statusColors = {
  offen: 'bg-amber-100 text-amber-800',
  in_verpackung: 'bg-blue-100 text-blue-800',
  fertig: 'bg-green-100 text-green-800',
  versendet: 'bg-gray-100 text-gray-600',
};

const statusLabels = {
  offen: 'Offen',
  in_verpackung: 'Wird verpackt',
  fertig: 'Fertig',
  versendet: 'Versendet',
};

/** Formatiert ein ISO/Date für die Badge-Anzeige (DD.MM.YYYY HH:MM). */
const formatScheduled = (value) => {
  if (!value) return '';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n) => String(n).padStart(2, '0');
  return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
};

/**
 * Laufzettel einer Picklisten-Position (CLAUDE.md 5.13).
 *
 * Geöffnet über den Logistik-Router (`/packing-items/{id}/running-sheet/pdf`),
 * nicht über `/running-sheets/…/pdf` aus dem Verkauf: dort bekam, wer nur
 * Logistik darf, ein 403 im neuen Tab. Ob es einen Laufzettel gibt, sagt der
 * Server je Position in `has_running_sheet`; ohne Laufzettel steht der Knopf
 * ausgegraut da, statt im neuen Tab eine Fehlermeldung zu öffnen. Fehlt das
 * Feld (ältere Antwort), gilt der Knopf als aktiv.
 *
 * Kein Ladezustand und kein Blob: der Laufzettel wird als Server-URL im neuen
 * Tab geöffnet (`utils/downloadFile.openPdfInNewTab`), Chrome blockiert
 * `blob:`-URLs im Iframe.
 */
export const LaufzettelButton = ({ item, toast }) => {
  if (item.has_running_sheet === false) {
    return (
      <Button size="sm" variant="outline" className="text-xs h-7" disabled
        title="Zu diesem Vorgang wurde noch kein Laufzettel angelegt"
        data-testid={`laufzettel-fehlt-${item.id}`}>
        <FileText className="h-3 w-3 mr-1" />
        Kein Laufzettel
      </Button>
    );
  }

  const openLaufzettel = async () => {
    if (!(await openPdfInNewTab(`/packing-items/${item.id}/running-sheet/pdf`))) {
      toast({ title: "Fehler", description: "Laufzettel konnte nicht geöffnet werden — bitte Popup-Blocker prüfen", variant: "destructive" });
    }
  };

  return (
    <Button size="sm" variant="outline" className="text-xs h-7" onClick={openLaufzettel}
      data-testid={`laufzettel-btn-${item.id}`}>
      <FileText className="h-3 w-3 mr-1" />
      Laufzettel
    </Button>
  );
};

const EURO_PALLET = { width: 80, length: 120, height: 14.4 };

const ExpandedItemForm = ({ item, toast, updateItem, onSendToWarehouse, onScheduleSend, onCancelSchedule, onReturnToPacklist, onBookSample, onCancelSampleRequest, onSplitOff }) => {
  const [local, setLocal] = useState({
    quantity_packed: item.quantity_packed ?? 0,
    status: item.status || 'offen',
    notes: item.notes || '',
    delivery_week_customer: item.delivery_week_customer || item.delivery_week_ab || '',
    delivery_year_customer: item.delivery_year_customer || item.delivery_year_ab || new Date().getFullYear()
  });
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);

  const change = (field, value) => {
    setLocal(prev => ({ ...prev, [field]: value }));
    setDirty(true);
  };

  const save = async () => {
    setSaving(true);
    await updateItem(item.id, {
      quantity_packed: parseInt(local.quantity_packed) || 0,
      status: local.status,
      notes: local.notes || null,
      delivery_week_customer: parseInt(local.delivery_week_customer) || null,
      delivery_year_customer: parseInt(local.delivery_year_customer) || null
    });
    setDirty(false);
    setSaving(false);
  };

  const canSendToWarehouse = item.status === 'offen' && !item.freight_group_id;
  const isScheduled = Boolean(item.scheduled_send_at);
  const canReturnToPacklist = ['in_verpackung', 'fertig'].includes(item.status);

  return (
    <div className="px-4 pb-4 border-t bg-gray-50/50 space-y-3">
      <div className="grid grid-cols-5 gap-3 pt-3">
        <div>
          <label className="text-xs text-gray-500">Liefer-KW</label>
          <div className="flex gap-1">
            <Input className="h-8 text-sm w-20" type="number" min="1" max="53"
              value={local.delivery_week_customer}
              onChange={(e) => change('delivery_week_customer', e.target.value)}
              placeholder="KW"
              data-testid={`delivery-week-${item.id}`} />
            <Input className="h-8 text-sm w-20" type="number" min="2020" max="2030"
              value={local.delivery_year_customer}
              onChange={(e) => change('delivery_year_customer', e.target.value)}
              placeholder="Jahr"
              data-testid={`delivery-year-${item.id}`} />
          </div>
        </div>
        <div>
          <label className="text-xs text-gray-500">Stk. verpackt</label>
          <Input className="h-8 text-sm" type="number" value={local.quantity_packed}
            onChange={(e) => change('quantity_packed', e.target.value)}
            data-testid={`pack-qty-${item.id}`} />
        </div>
        <div>
          <label className="text-xs text-gray-500">Status</label>
          <div className={`h-8 flex items-center px-2 text-sm rounded ${statusColors[item.status] || 'bg-gray-100'}`}>
            {statusLabels[item.status] || item.status}
          </div>
        </div>
        <div>
          <label className="text-xs text-gray-500">Maße (B x L)</label>
          <p className="text-sm font-medium mt-1">{masseText(item.width, item.length) || '-'}</p>
        </div>
        <div>
          <label className="text-xs text-gray-500">Interne Notizen</label>
          <Input className="h-8 text-sm" value={local.notes}
            onChange={(e) => change('notes', e.target.value)} placeholder="Notizen..." />
        </div>
      </div>
      <div className="flex items-center justify-between pt-2">
        <div className="flex gap-2 items-center flex-wrap">
          {(item.running_sheet_id || item.quote_id) && (
            <LaufzettelButton item={item} toast={toast} />
          )}
          {canSendToWarehouse && !isScheduled && (
            <>
              <Button size="sm" className="text-xs h-7 bg-[#86154B] hover:bg-[#6e1140]"
                data-testid={`send-to-warehouse-${item.id}`}
                onClick={() => onSendToWarehouse([item.id])}>
                <PackageCheck className="h-3 w-3 mr-1" /> An Kommissionierung senden
              </Button>
              <Button size="sm" variant="outline" className="text-xs h-7"
                data-testid={`schedule-send-${item.id}`}
                title="Geplant senden..."
                onClick={() => onScheduleSend([item.id])}>
                <CalendarClock className="h-3 w-3 mr-1" /> Geplant senden...
              </Button>
              {/* Wurde im Wareneingang schon ein Muster zurückbehalten, ist die
                  Menge dort längst abgezogen — dann nur der Hinweis. */}
              {item.incoming_sample_quantity > 0 ? (
                <span className="text-[11px] text-gray-500 bg-gray-100 px-2 py-1 rounded inline-flex items-center gap-1"
                  data-testid={`incoming-sample-hint-${item.id}`}>
                  <FlaskConical className="h-3 w-3" />
                  Muster: {item.incoming_sample_quantity.toLocaleString('de-DE')} Stk. im Wareneingang
                </span>
              ) : item.sample_request ? (
                <span className="text-[11px] font-semibold text-purple-700 bg-purple-100 px-2 py-1 rounded inline-flex items-center gap-1"
                  data-testid={`sample-request-badge-${item.id}`}>
                  <FlaskConical className="h-3 w-3" />
                  Muster beauftragt: {item.sample_request.quantity.toLocaleString('de-DE')} Stk.
                  <button type="button" className="ml-1 underline hover:no-underline"
                    onClick={() => onBookSample(item)}>ändern</button>
                  <button type="button" className="underline hover:no-underline"
                    onClick={() => onCancelSampleRequest(item)}>verwerfen</button>
                </span>
              ) : (
                <Button size="sm" variant="outline" className="text-xs h-7"
                  data-testid={`book-sample-${item.id}`}
                  title="Musterentnahme für Lager/Kommissionierung beauftragen"
                  onClick={() => onBookSample(item)}>
                  <FlaskConical className="h-3 w-3 mr-1" /> Muster entnehmen
                </Button>
              )}
              <Button size="sm" variant="outline" className="text-xs h-7"
                data-testid={`split-off-lager-${item.id}`}
                title="Menge als Lagerware in den Lagerbestand buchen"
                onClick={() => onSplitOff(item, 'lager')}>
                <Warehouse className="h-3 w-3 mr-1" /> Zum Lager schicken
              </Button>
              <Button size="sm" variant="outline" className="text-xs h-7"
                data-testid={`split-off-teilbestellung-${item.id}`}
                title="Teilmenge an die Kommissionierung senden, Rest bleibt offen"
                onClick={() => onSplitOff(item, 'teilbestellung')}>
                <SplitSquareHorizontal className="h-3 w-3 mr-1" /> Teilbestellung
              </Button>
            </>
          )}
          {canSendToWarehouse && isScheduled && (
            <>
              <span className="text-[11px] font-semibold text-amber-700 bg-amber-100 px-2 py-1 rounded inline-flex items-center gap-1"
                data-testid={`scheduled-badge-${item.id}`}>
                <CalendarClock className="h-3 w-3" /> Geplant: {formatScheduled(item.scheduled_send_at)}
              </span>
              <Button size="sm" variant="outline" className="text-xs h-7"
                data-testid={`cancel-schedule-${item.id}`}
                onClick={() => onCancelSchedule([item.id])}>
                <X className="h-3 w-3 mr-1" /> Planung aufheben
              </Button>
            </>
          )}
          {canReturnToPacklist && (
            <Button size="sm" variant="outline" className="text-xs h-7 border-amber-300 text-amber-700 hover:bg-amber-50"
              data-testid={`return-to-packlist-${item.id}`}
              onClick={() => onReturnToPacklist([item.id])}>
              <Undo2 className="h-3 w-3 mr-1" /> Zurück in Pickliste
            </Button>
          )}
        </div>
        <Button size="sm" onClick={save} disabled={!dirty || saving}
          className={`text-xs h-8 px-4 ${dirty ? 'bg-[#86154B] hover:bg-[#6e1140]' : 'bg-gray-300'}`}
          data-testid={`save-item-${item.id}`}>
          <Save className="h-3 w-3 mr-1" /> {saving ? 'Speichern...' : 'Speichern'}
        </Button>
      </div>
    </div>
  );
};

const SortHeader = ({ label, sortKey, sortConfig, onSort, align = 'left' }) => {
  const active = sortConfig.key === sortKey;
  const Icon = active ? (sortConfig.direction === 'asc' ? ChevronUp : ChevronDown) : ChevronsUpDown;
  const alignCls = align === 'center' ? 'justify-center' : align === 'right' ? 'justify-end' : 'justify-start';
  return (
    <button
      type="button"
      onClick={() => onSort(sortKey)}
      className={`flex items-center gap-1 ${alignCls} hover:text-gray-800 transition-colors uppercase tracking-wider`}
      data-testid={`sort-header-${sortKey}`}
    >
      <span>{label}</span>
      <Icon className={`h-3 w-3 ${active ? 'text-[#86154B]' : 'text-gray-300'}`} />
    </button>
  );
};

const PacklistTab = ({ toast }) => {
  const confirm = useConfirm();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [expandedIds, setExpandedIds] = useState(new Set());
  const [statusFilter, setStatusFilter] = useState('offen');
  const [scheduledOnly, setScheduledOnly] = useState(false);
  const [selectedIds, setSelectedIds] = useState(new Set());
  const [sendingToWarehouse, setSendingToWarehouse] = useState(false);
  const [sortConfig, setSortConfig] = useState({ key: 'delivery_week', direction: 'asc' });
  const [scheduleModal, setScheduleModal] = useState({ open: false, ids: [], submitting: false });
  const [sampleModal, setSampleModal] = useState({ open: false, item: null, submitting: false });
  const [splitOffModal, setSplitOffModal] = useState({ open: false, item: null, target: 'lager', submitting: false });
  // Kein `warehouseCustomerId` mehr nötig: Lagerware wird serverseitig über
  // `for_packlist` ausgeblendet, das Kennzeichnen per Badge entfällt damit.
  useEffect(() => { loadItems(); }, []);

  const loadItems = async () => {
    setLoading(true);
    try {
      // Wir laden alle Status auf einmal, damit die Badge-Counts und der Geplant-Toggle
      // ohne weitere Requests bedient werden können. Die Mongo-Query ist über `to_list(1000)` gedeckelt.
      // `for_packlist` blendet serverseitig Lagerware (gehört in den Lagerbestand-Tab)
      // und erledigte Positionen ohne offene Menge aus – siehe get_packing_items.
      const res = await apiClient.get(`/packing-items?for_packlist=true`);
      setItems(res.data || []);
    } catch { setItems([]); }
    setLoading(false);
  };

  const updateItem = async (id, data) => {
    try {
      await apiClient.put(`/packing-items/${id}`, data);
      loadItems();
    } catch {
      toast({ title: "Fehler", description: "Aktualisierung fehlgeschlagen", variant: "destructive" });
    }
  };

  const groupPalette = async () => {
    if (selectedIds.size < 2) {
      toast({ title: "Hinweis", description: "Mindestens 2 Positionen auswählen", variant: "destructive" });
      return;
    }
    // Validate same customer
    const selectedItems = items.filter(i => selectedIds.has(i.id));
    const customerIds = new Set(selectedItems.map(i => i.customer_id).filter(Boolean));
    if (customerIds.size > 1) {
      toast({ title: "Fehler", description: "Frachtgruppe kann nur aus Positionen desselben Kunden erstellt werden", variant: "destructive" });
      return;
    }
    try {
      await apiClient.post('/packing-items/group-freight', Array.from(selectedIds));
      toast({ title: "Gruppiert", description: `${selectedIds.size} Positionen in Frachtgruppe` });
      setSelectedIds(new Set());
      loadItems();
    } catch (err) {
      toast({ title: "Fehler", description: err.response?.data?.detail || "Gruppierung fehlgeschlagen", variant: "destructive" });
    }
  };

  const ungroupPalette = async (groupId) => {
    try {
      await apiClient.post('/packing-items/ungroup-freight', { freight_group_id: groupId });
      toast({ title: "Entgruppiert", description: "Frachtgruppe wurde aufgelöst" });
      loadItems();
    } catch { toast({ title: "Fehler", description: "Entgruppierung fehlgeschlagen", variant: "destructive" }); }
  };

  const toggleUrgent = async (itemId) => {
    try {
      await apiClient.put(`/packing-items/${itemId}/toggle-urgent`);
      loadItems();
    } catch {
      toast({ title: "Fehler", variant: "destructive" });
    }
  };

  const toggleGroupUrgent = async (groupId, currentUrgent) => {
    try {
      await apiClient.post('/packing-items/toggle-urgent-group', {
        freight_group_id: groupId,
        is_urgent: !currentUrgent
      });
      loadItems();
    } catch {
      toast({ title: "Fehler", variant: "destructive" });
    }
  };

  const toggleAnonymous = async (itemId) => {
    try {
      await apiClient.put(`/packing-items/${itemId}/toggle-anonymous`);
      loadItems();
    } catch {
      toast({ title: "Fehler", variant: "destructive" });
    }
  };

  const toggleGroupAnonymous = async (groupId, currentAnonymous) => {
    try {
      await apiClient.post('/packing-items/toggle-anonymous-group', {
        freight_group_id: groupId,
        is_anonymous: !currentAnonymous
      });
      loadItems();
    } catch {
      toast({ title: "Fehler", variant: "destructive" });
    }
  };

  /**
   * Sendet eine Liste von Items mit ihrer KOMPLETTEN offenen Menge an die
   * Verpackung. Teilmengen laufen über die eigenen Aktionen der Position
   * (Teilbestellung / Zum Lager schicken / Als Muster buchen).
   */
  const sendToWarehouse = async (itemIds) => {
    if (!itemIds || itemIds.length === 0) return;
    setSendingToWarehouse(true);
    try {
      const res = await apiClient.post('/packing-items/send-to-warehouse', {
        packing_item_ids: itemIds,
      });
      toast({ title: "Gesendet", description: res.data.message });
      setSelectedIds(new Set());
      loadItems();
    } catch {
      toast({ title: "Fehler", description: "Senden fehlgeschlagen", variant: "destructive" });
    }
    setSendingToWarehouse(false);
  };

  /** Teilmenge abspalten – als Lagerware oder als Teilbestellung. */
  const openSplitOffModal = (item, target) =>
    setSplitOffModal({ open: true, item, target, submitting: false });
  const closeSplitOffModal = () =>
    setSplitOffModal({ open: false, item: null, target: 'lager', submitting: false });

  const confirmSplitOff = async ({ quantity, note }) => {
    setSplitOffModal((prev) => ({ ...prev, submitting: true }));
    try {
      const res = await apiClient.post('/packing-items/split-off', {
        packing_item_id: splitOffModal.item.id,
        quantity,
        target: splitOffModal.target,
        note,
      });
      toast({ title: 'Aufgeteilt', description: res.data.message });
      closeSplitOffModal();
      loadItems();
    } catch (err) {
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Aufteilen fehlgeschlagen',
        variant: 'destructive',
      });
      setSplitOffModal((prev) => ({ ...prev, submitting: false }));
    }
  };

  /** Musterentnahme beauftragen – nutzt dasselbe Modal wie der Wareneingang,
   *  nur mit `quantity_production` als Bezugsmenge. Gebucht wird hier noch
   *  nichts: die Menge sinkt erst, wenn Lager/Verpackung die Entnahme
   *  bestätigt. */
  const openSampleModal = (item) => setSampleModal({ open: true, item, submitting: false });
  const closeSampleModal = () => setSampleModal({ open: false, item: null, submitting: false });

  const confirmSampleBooking = async ({ quantity, location, note }) => {
    setSampleModal((prev) => ({ ...prev, submitting: true }));
    try {
      const res = await apiClient.post('/samples/from-packing-item', {
        packing_item_id: sampleModal.item.id,
        quantity, location, note,
      });
      toast({ title: 'Musterentnahme beauftragt', description: res.data.message });
      closeSampleModal();
      loadItems();
    } catch (err) {
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Beauftragung fehlgeschlagen',
        variant: 'destructive',
      });
      setSampleModal((prev) => ({ ...prev, submitting: false }));
    }
  };

  /** Offenen Musterauftrag wieder zurücknehmen (es war nie etwas abgezogen). */
  const cancelSampleRequest = async (item) => {
    if (!(await confirm(`Musterauftrag über ${item.sample_request?.quantity} Stk. verwerfen?`))) return;
    try {
      const res = await apiClient.delete(`/samples/packing-request/${item.id}`);
      toast({ title: 'Verworfen', description: res.data.message });
      loadItems();
    } catch (err) {
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Verwerfen fehlgeschlagen',
        variant: 'destructive',
      });
    }
  };

  const openScheduleModal = (itemIds) => {
    if (!itemIds || itemIds.length === 0) return;
    setScheduleModal({ open: true, ids: itemIds, submitting: false });
  };

  const closeScheduleModal = () => {
    setScheduleModal({ open: false, ids: [], submitting: false });
  };

  const confirmScheduleSend = async (isoString) => {
    setScheduleModal((prev) => ({ ...prev, submitting: true }));
    try {
      const res = await apiClient.post('/packing-items/schedule-send', {
        packing_item_ids: scheduleModal.ids,
        scheduled_at: isoString,
      });
      toast({ title: "Geplant", description: res.data.message });
      setSelectedIds(new Set());
      closeScheduleModal();
      loadItems();
    } catch (err) {
      toast({
        title: "Fehler",
        description: err.response?.data?.detail || "Planung fehlgeschlagen",
        variant: "destructive",
      });
      setScheduleModal((prev) => ({ ...prev, submitting: false }));
    }
  };

  const cancelSchedule = async (itemIds) => {
    try {
      const res = await apiClient.post('/packing-items/cancel-schedule', {
        packing_item_ids: itemIds,
      });
      toast({ title: "Aufgehoben", description: res.data.message });
      loadItems();
    } catch (err) {
      toast({
        title: "Fehler",
        description: err.response?.data?.detail || "Aufheben fehlgeschlagen",
        variant: "destructive",
      });
    }
  };

  const returnToPacklist = async (itemIds) => {
    if (!itemIds || itemIds.length === 0) return;
    const ok = await confirm({
      title: 'Zurück in Pickliste',
      description: itemIds.length === 1
        ? 'Soll diese Position aus Lager/Kommissionierung wieder zurück in die Pickliste (Status "Offen") geholt werden? Eine bestehende Frachtgruppen-Zuordnung wird aufgehoben.'
        : `Sollen ${itemIds.length} Positionen aus Lager/Kommissionierung wieder zurück in die Pickliste (Status "Offen") geholt werden? Bestehende Frachtgruppen-Zuordnungen werden aufgehoben.`,
      confirmText: 'Zurückholen',
      cancelText: 'Abbrechen',
    });
    if (!ok) return;
    try {
      const res = await apiClient.post('/packing-items/return-to-packlist', {
        packing_item_ids: itemIds,
      });
      toast({ title: 'Zurückgeholt', description: res.data.message });
      setSelectedIds(new Set());
      loadItems();
    } catch (err) {
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Zurückholen fehlgeschlagen',
        variant: 'destructive',
      });
    }
  };

  const requestSort = (key) => {
    setSortConfig((prev) => {
      if (prev.key === key) {
        return { key, direction: prev.direction === 'asc' ? 'desc' : 'asc' };
      }
      return { key, direction: 'asc' };
    });
  };

  const toggleExpand = (id) => {
    setExpandedIds(prev => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  const toggleSelect = (id) => {
    setSelectedIds(prev => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  const getDeliveryWeek = (item) => {
    if (item.delivery_week_customer) return { kw: item.delivery_week_customer, source: 'Kundenwunsch' };
    if (item.delivery_week_ab) return { kw: item.delivery_week_ab, source: 'AB' };
    return { kw: '-', source: '' };
  };

  // Counts pro Status + geplante (für Badge-Anzeige).
  const counts = useMemo(() => {
    const c = { offen: 0, in_verpackung: 0, fertig: 0, versendet: 0, scheduled: 0 };
    items.forEach((i) => {
      if (c[i.status] !== undefined) c[i.status] += 1;
      if (i.scheduled_send_at) c.scheduled += 1;
    });
    return c;
  }, [items]);

  const filtered = items.filter(i => {
    // Status-Filter (leer = alle Status)
    if (statusFilter && i.status !== statusFilter) return false;
    // "Nur geplante"-Toggle
    if (scheduledOnly && !i.scheduled_send_at) return false;
    // Volltextsuche
    if (!search) return true;
    const s = search.toLowerCase();
    return (i.customer_name || '').toLowerCase().includes(s) ||
           (i.article_name || '').toLowerCase().includes(s) ||
           (i.order_number || '').toLowerCase().includes(s) ||
           (i.customer_number || '').toLowerCase().includes(s);
  });

  /** Sort-Key Extraktion. */
  const getSortValue = (item, key) => {
    switch (key) {
      case 'customer_number': return (item.customer_number || '').toString().toLowerCase();
      case 'customer_name': return (item.customer_name || '').toString().toLowerCase();
      case 'article_name': return (item.article_name || '').toString().toLowerCase();
      case 'order_number': return (item.order_number || '').toString().toLowerCase();
      case 'delivery_week': {
        const kw = parseInt(item.delivery_week_customer || item.delivery_week_ab) || 0;
        const yr = parseInt(item.delivery_year_customer || item.delivery_year_ab) || 0;
        return yr * 100 + kw;
      }
      case 'quantity': return (parseInt(item.quantity_packed) || 0);
      case 'status': return (item.status || '');
      default: return 0;
    }
  };

  const sortedFiltered = useMemo(() => {
    const arr = [...filtered];
    arr.sort((a, b) => {
      const av = getSortValue(a, sortConfig.key);
      const bv = getSortValue(b, sortConfig.key);
      let cmp = 0;
      if (typeof av === 'number' && typeof bv === 'number') {
        cmp = av - bv;
      } else {
        cmp = String(av).localeCompare(String(bv), 'de');
      }
      return sortConfig.direction === 'asc' ? cmp : -cmp;
    });
    return arr;
  }, [filtered, sortConfig.key, sortConfig.direction]);

  // Group by freight_group_id
  const groups = {};
  const ungrouped = [];
  sortedFiltered.forEach(item => {
    if (item.freight_group_id) {
      if (!groups[item.freight_group_id]) groups[item.freight_group_id] = [];
      groups[item.freight_group_id].push(item);
    } else {
      ungrouped.push(item);
    }
  });

  const exportPdf = async () => {
    // Im neuen Tab anzeigen statt herunterladen (`openPdfInNewTab`).
    if (!(await openPdfInNewTab('/packing-items/pdf/export'))) {
      toast({ title: "Fehler", description: "PDF konnte nicht geöffnet werden — bitte Popup-Blocker prüfen", variant: "destructive" });
    }
  };

  // Check if selected items can be sent to warehouse (all must be status 'offen' and not scheduled)
  const selectedOpenItems = items.filter(i => selectedIds.has(i.id) && i.status === 'offen' && !i.scheduled_send_at);
  const selectedSchedulableItems = items.filter(i => selectedIds.has(i.id) && i.status === 'offen' && !i.scheduled_send_at);
  // Selektierte Items, die in der Packliste zurückgeholt werden können.
  const selectedReturnableItems = items.filter(i => selectedIds.has(i.id) && ['in_verpackung', 'fertig'].includes(i.status));

  const renderItem = (item) => {
    const expanded = expandedIds.has(item.id);
    const selected = selectedIds.has(item.id);
    const dw = getDeliveryWeek(item);
    const packNow = isPackNow(item);
    const pastDue = isPastDue(item);
    const effectiveUrgent = item.is_urgent || pastDue;
    const isScheduled = Boolean(item.scheduled_send_at);

    // Hintergrundfarbe: eilig (rot) > geplant (amber) > jetzt verpacken (grün) > standard
    let rowBg = '';
    if (effectiveUrgent) {
      rowBg = 'bg-red-50/40';
    } else if (isScheduled) {
      rowBg = 'bg-amber-50/40';
    } else if (packNow) {
      rowBg = 'bg-green-50/50';
    }

    return (
      <div key={item.id} className={`border rounded-lg mb-2 ${selected ? 'ring-2 ring-blue-400' : ''} ${item.freight_group_id ? 'border-l-4 border-l-purple-400' : ''} ${rowBg}`} data-testid={`packlist-item-${item.id}`}>
        <div className="flex items-center gap-3 p-3 cursor-pointer hover:bg-gray-50/60" onClick={() => toggleExpand(item.id)}>
          {!item.freight_group_id && item.status === 'offen' ? (
            <input type="checkbox" checked={selected} onChange={(e) => { e.stopPropagation(); toggleSelect(item.id); }} onClick={(e) => e.stopPropagation()} className="h-4 w-4 rounded" />
          ) : (
            <div className="w-4" />
          )}
          {expanded ? <ChevronDown className="h-4 w-4 text-gray-400" /> : <ChevronRight className="h-4 w-4 text-gray-400" />}
          <div className="flex-1">
          <div className="grid grid-cols-8 gap-2 text-sm items-center">
            <span className="font-medium truncate">{item.customer_number || '-'}</span>
            <span className="truncate">{item.customer_name || '-'}</span>
            <span className="truncate">{item.article_name || '-'}</span>
            <span className="text-center">{item.order_number || '-'}</span>
            <span className="text-center" title={dw.source}>KW {dw.kw} <span className="text-xs text-gray-400">({dw.source})</span></span>
            <span className="text-right">{item.quantity_packed}/{item.quantity_production}</span>
            <span className={`text-center text-xs px-2 py-0.5 rounded-full w-fit mx-auto ${statusColors[item.status] || 'bg-gray-100'}`}>
              {statusLabels[item.status] || item.status}
            </span>
            <div className="flex items-center justify-end gap-1">
              {item.is_anonymous && (
                <span className="text-[10px] font-bold text-indigo-600 bg-indigo-100 px-1.5 py-0.5 rounded">ANONYM</span>
              )}
              {isScheduled && (
                <span className="text-[10px] font-bold text-amber-700 bg-amber-100 px-1.5 py-0.5 rounded inline-flex items-center gap-1"
                  data-testid={`scheduled-row-badge-${item.id}`}
                  title={`Geplant für ${formatScheduled(item.scheduled_send_at)}`}>
                  <CalendarClock className="h-3 w-3" /> GEPLANT
                </span>
              )}
              {effectiveUrgent && (
                <span className="text-[10px] font-bold text-red-600 bg-red-100 px-1.5 py-0.5 rounded">{pastDue && !item.is_urgent ? 'ÜBERFÄLLIG' : 'EILIG'}</span>
              )}
              {packNow && !effectiveUrgent && (
                <span className="text-[10px] font-bold text-green-700 bg-green-100 px-1.5 py-0.5 rounded" data-testid={`pack-now-badge-${item.id}`}>JETZT VERPACKEN</span>
              )}
              {item.status === 'offen' && !item.freight_group_id && (
                <button
                  className={`h-6 w-6 rounded flex items-center justify-center transition-colors ${item.is_anonymous ? 'bg-indigo-100 text-indigo-600 hover:bg-indigo-200' : 'bg-gray-100 text-gray-400 hover:bg-indigo-100 hover:text-indigo-600'}`}
                  onClick={(e) => { e.stopPropagation(); toggleAnonymous(item.id); }}
                  title={item.is_anonymous ? 'Anonym entfernen' : 'Als Anonym markieren'}
                  data-testid={`anonymous-btn-${item.id}`}
                >
                  <EyeOff className="h-3.5 w-3.5" />
                </button>
              )}
              {item.status === 'offen' && !item.freight_group_id && (
                <button
                  className={`h-6 w-6 rounded flex items-center justify-center transition-colors ${item.is_urgent ? 'bg-red-100 text-red-600 hover:bg-red-200' : 'bg-gray-100 text-gray-400 hover:bg-amber-100 hover:text-amber-600'}`}
                  onClick={(e) => { e.stopPropagation(); toggleUrgent(item.id); }}
                  title={item.is_urgent ? 'EILIG entfernen' : 'Als EILIG markieren'}
                  data-testid={`urgent-btn-${item.id}`}
                >
                  <Flame className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>
          {/* Boxen aus den Lieferungen im Produktionsplan, nur an der
              ursprünglichen Position (Server: `boxen_der_positionen`, §5.5). */}
          {item.box_count > 0 && (
            <div className="mt-1 text-xs text-gray-600 flex items-center gap-1" data-testid={`packlist-boxes-${item.id}`}>
              <Package className="h-3 w-3 text-gray-400" />
              <span className="font-mono">{boxenText(item.boxes)}</span>
              <span className="text-gray-400">·</span>
              <span className="font-medium">{boxenAnzahlText(item.box_count)}</span>
            </div>
          )}
          </div>
        </div>

        {expanded && (
          <ExpandedItemForm
            /* Das Formular hält Menge/Status in lokalem State, der nur beim
               Mount aus `item` initialisiert wird. Ändern sich die Mengen
               serverseitig (z. B. durch eine Musterbuchung), bliebe „Stk.
               verpackt" sonst auf dem alten Wert stehen, bis man die Zeile
               zuklappt. Der Key erzwingt in genau diesem Fall einen Remount. */
            key={`${item.id}-${item.quantity_packed}-${item.quantity_production}-${item.status}`}
            item={item}
            toast={toast}
            updateItem={updateItem}
            onSendToWarehouse={sendToWarehouse}
            onScheduleSend={openScheduleModal}
            onCancelSchedule={cancelSchedule}
            onReturnToPacklist={returnToPacklist}
            onBookSample={openSampleModal}
            onCancelSampleRequest={cancelSampleRequest}
            onSplitOff={openSplitOffModal}
          />
        )}
      </div>
    );
  };

  return (
    <div className="space-y-4">
      {/* Filter-Badges (Status + Geplant) */}
      <PacklistBadgeFilters
        statusFilter={statusFilter}
        setStatusFilter={setStatusFilter}
        scheduledOnly={scheduledOnly}
        setScheduledOnly={setScheduledOnly}
        counts={counts}
      />

      {/* Header */}
      <div className="flex items-center justify-between gap-3">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-2.5 top-2 h-4 w-4 text-gray-400" />
          <Input className="pl-8 h-8 text-sm" placeholder="Suchen..." value={search} onChange={(e) => setSearch(e.target.value)} data-testid="packlist-search" />
        </div>
        <div className="flex gap-2 items-center">
          {selectedIds.size >= 2 && (
            <Button size="sm" variant="outline" className="h-8 text-xs" onClick={groupPalette} data-testid="group-freight-btn">
              <Combine className="h-3.5 w-3.5 mr-1" /> Frachtgruppe erstellen ({selectedIds.size})
            </Button>
          )}
          {selectedOpenItems.length >= 1 && (
            <Button size="sm" className="h-8 text-xs bg-[#86154B] hover:bg-[#6e1140]" data-testid="send-to-warehouse-selected-btn"
              disabled={sendingToWarehouse}
              onClick={() => sendToWarehouse(selectedOpenItems.map(i => i.id))}>
              <PackageCheck className="h-3.5 w-3.5 mr-1" /> An Kommissionierung ({selectedOpenItems.length})
            </Button>
          )}
          {selectedSchedulableItems.length >= 1 && (
            <Button size="sm" variant="outline" className="h-8 text-xs" data-testid="schedule-send-selected-btn"
              onClick={() => openScheduleModal(selectedSchedulableItems.map(i => i.id))}>
              <CalendarClock className="h-3.5 w-3.5 mr-1" /> Geplant senden ({selectedSchedulableItems.length})
            </Button>
          )}
          {selectedReturnableItems.length >= 1 && (
            <Button size="sm" variant="outline" className="h-8 text-xs border-amber-300 text-amber-700 hover:bg-amber-50"
              data-testid="return-to-packlist-selected-btn"
              onClick={() => returnToPacklist(selectedReturnableItems.map(i => i.id))}>
              <Undo2 className="h-3.5 w-3.5 mr-1" /> Zurück in Pickliste ({selectedReturnableItems.length})
            </Button>
          )}
          <Button size="sm" variant="outline" className="h-8 text-xs" onClick={exportPdf} data-testid="export-packlist-pdf">
            <Download className="h-3.5 w-3.5 mr-1" /> PDF
          </Button>
        </div>
      </div>

      {/* Kopf und Zeilen teilen sich feste Spalten: schmal wird die Liste als
          Ganzes gewischt, statt zusammengedrueckt zu werden. Ohne Zeilen keine
          Mindestbreite, sonst stuende der Leerhinweis ausserhalb des Bildes. */}
      <div className="max-md:overflow-x-auto">
        <div className={`${filtered.length > 0 ? 'max-md:min-w-[60rem] ' : ''}space-y-4`}>
          {/* Table header */}
          <div className="grid grid-cols-8 gap-2 px-12 text-xs font-medium text-gray-500 uppercase tracking-wider">
            <SortHeader label="Kd-Nr." sortKey="customer_number" sortConfig={sortConfig} onSort={requestSort} />
            <SortHeader label="Kunde" sortKey="customer_name" sortConfig={sortConfig} onSort={requestSort} />
            <SortHeader label="Artikel" sortKey="article_name" sortConfig={sortConfig} onSort={requestSort} />
            <SortHeader label="Bestellung" sortKey="order_number" sortConfig={sortConfig} onSort={requestSort} align="center" />
            <SortHeader label="Liefer-KW" sortKey="delivery_week" sortConfig={sortConfig} onSort={requestSort} align="center" />
            <SortHeader label="Verpackt/Prod." sortKey="quantity" sortConfig={sortConfig} onSort={requestSort} align="right" />
            <SortHeader label="Status" sortKey="status" sortConfig={sortConfig} onSort={requestSort} align="center" />
            <span></span>
          </div>

          {/* Items */}
          {loading ? (
            <div className="text-center py-8 text-gray-500">Laden...</div>
          ) : filtered.length === 0 ? (
            <div className="text-center py-12 text-gray-400">
              <Package className="h-10 w-10 mx-auto mb-2 opacity-50" />
              <p className="text-sm">Keine Positionen in der Pickliste</p>
              <p className="text-xs mt-1">Importieren Sie Positionen aus einer Bestellung</p>
            </div>
          ) : (
            <div>
              {/* Palette groups */}
              {Object.entries(groups).map(([gid, gItems]) => {
                const totalHeight = gItems.reduce((s, i) => s + (parseFloat(i.palette_height) || 0), 0);
                const hasEuro = gItems.some(i => i.palette_type === 'euro');
                const allOffen = gItems.every(i => i.status === 'offen');
                const anyUrgent = gItems.some(i => i.is_urgent);
                const anyAnonymous = gItems.some(i => i.is_anonymous);
                const anyPackNow = gItems.some(i => isPackNow(i));
                const anyPastDue = gItems.some(i => isPastDue(i));
                const effectiveGroupUrgent = anyUrgent || anyPastDue;
                const groupScheduledAt = gItems.find(i => i.scheduled_send_at)?.scheduled_send_at;
                const isGroupScheduled = Boolean(groupScheduledAt);

                // Gruppen-Rahmenfarbe: eilig (rot) > geplant (amber) > jetzt verpacken (grün) > anonym (indigo) > standard (lila)
                let groupStyle = 'border-purple-200 bg-purple-50/30';
                if (effectiveGroupUrgent) {
                  groupStyle = 'border-red-200 bg-red-50/20';
                } else if (isGroupScheduled) {
                  groupStyle = 'border-amber-300 bg-amber-50/30';
                } else if (anyPackNow) {
                  groupStyle = 'border-green-300 bg-green-50/30';
                } else if (anyAnonymous) {
                  groupStyle = 'border-indigo-200 bg-indigo-50/20';
                }

                return (
                  <div key={gid} className={`mb-3 border-2 rounded-lg p-2 ${groupStyle}`} data-testid={`freight-group-${gid}`}>
                    <div className="flex items-center justify-between mb-2 px-2">
                      <div className="flex items-center gap-2">
                        <Combine className="h-4 w-4 text-purple-500" />
                        <span className="text-xs font-medium text-purple-700">Frachtgruppe ({gItems.length} Positionen)</span>
                        {totalHeight > 0 && (
                          <span className="text-xs text-gray-500">
                            Gesamthöhe: {totalHeight.toFixed(1)} cm
                            {hasEuro && <span className="text-gray-400"> +{EURO_PALLET.height}</span>}
                          </span>
                        )}
                        {anyAnonymous && (
                          <span className="text-[10px] font-bold text-indigo-600 bg-indigo-100 px-1.5 py-0.5 rounded">ANONYM</span>
                        )}
                        {effectiveGroupUrgent && (
                          <span className="text-[10px] font-bold text-red-600 bg-red-100 px-1.5 py-0.5 rounded">{anyPastDue && !anyUrgent ? 'ÜBERFÄLLIG' : 'EILIG'}</span>
                        )}
                        {anyPackNow && !effectiveGroupUrgent && (
                          <span className="text-[10px] font-bold text-green-700 bg-green-100 px-1.5 py-0.5 rounded" data-testid={`pack-now-group-badge-${gid}`}>JETZT VERPACKEN</span>
                        )}
                        {isGroupScheduled && (
                          <span className="text-[10px] font-bold text-amber-700 bg-amber-100 px-1.5 py-0.5 rounded inline-flex items-center gap-1"
                            data-testid={`scheduled-group-badge-${gid}`}>
                            <CalendarClock className="h-3 w-3" /> GEPLANT: {formatScheduled(groupScheduledAt)}
                          </span>
                        )}
                      </div>
                      <div className="flex gap-2">
                        {allOffen && (
                          <button
                            className="h-7 px-2 rounded text-xs flex items-center gap-1 bg-gray-100 text-gray-500 hover:bg-gray-200 transition-colors"
                            onClick={() => ungroupPalette(gid)}
                            data-testid={`ungroup-freight-btn-${gid}`}
                          >
                            <Unlink className="h-3.5 w-3.5" /> Entgruppieren
                          </button>
                        )}
                        <button
                          className={`h-7 px-2 rounded text-xs flex items-center gap-1 transition-colors ${anyAnonymous ? 'bg-indigo-100 text-indigo-600 hover:bg-indigo-200' : 'bg-gray-100 text-gray-500 hover:bg-indigo-100 hover:text-indigo-600'}`}
                          onClick={() => toggleGroupAnonymous(gid, anyAnonymous)}
                          data-testid={`anonymous-group-btn-${gid}`}
                        >
                          <EyeOff className="h-3.5 w-3.5" /> {anyAnonymous ? 'Anonym entfernen' : 'Anonym'}
                        </button>
                        <button
                          className={`h-7 px-2 rounded text-xs flex items-center gap-1 transition-colors ${anyUrgent ? 'bg-red-100 text-red-600 hover:bg-red-200' : 'bg-gray-100 text-gray-500 hover:bg-amber-100 hover:text-amber-600'}`}
                          onClick={() => toggleGroupUrgent(gid, anyUrgent)}
                          data-testid={`urgent-group-btn-${gid}`}
                        >
                          <Flame className="h-3.5 w-3.5" /> {anyUrgent ? 'Eilig entfernen' : 'Eilig'}
                        </button>
                        {allOffen && !isGroupScheduled && (
                          <Button size="sm" className="text-xs h-7 bg-[#86154B] hover:bg-[#6e1140]"
                            data-testid={`send-to-warehouse-group-${gid}`}
                            disabled={sendingToWarehouse}
                            onClick={() => sendToWarehouse(gItems.map(i => i.id))}>
                            <PackageCheck className="h-3 w-3 mr-1" /> An Kommissionierung senden
                          </Button>
                        )}
                        {allOffen && !isGroupScheduled && (
                          <Button size="sm" variant="outline" className="text-xs h-7"
                            data-testid={`schedule-send-group-${gid}`}
                            onClick={() => openScheduleModal(gItems.map(i => i.id))}>
                            <CalendarClock className="h-3 w-3 mr-1" /> Geplant senden...
                          </Button>
                        )}
                        {allOffen && isGroupScheduled && (
                          <Button size="sm" variant="outline" className="text-xs h-7"
                            data-testid={`cancel-schedule-group-${gid}`}
                            onClick={() => cancelSchedule(gItems.map(i => i.id))}>
                            <X className="h-3 w-3 mr-1" /> Planung aufheben
                          </Button>
                        )}
                      </div>
                    </div>
                    {gItems.map(renderItem)}
                  </div>
                );
              })}
              {ungrouped.map(renderItem)}
            </div>
          )}
        </div>
      </div>

      <ScheduledSendModal
        open={scheduleModal.open}
        onClose={closeScheduleModal}
        onConfirm={confirmScheduleSend}
        count={scheduleModal.ids.length}
        submitting={scheduleModal.submitting}
      />

      <SampleBookingModal
        open={sampleModal.open}
        onClose={closeSampleModal}
        onConfirm={confirmSampleBooking}
        item={sampleModal.item}
        submitting={sampleModal.submitting}
        quantityLabel="Offene Menge"
        hint="Wird als Auftrag an Lager/Kommissionierung hinterlegt. Die Menge sinkt erst, wenn die Entnahme dort bestätigt wird."
        confirmLabel="Entnahme beauftragen"
        title="Musterentnahme beauftragen"
      />

      <SplitOffModal
        open={splitOffModal.open}
        onClose={closeSplitOffModal}
        onConfirm={confirmSplitOff}
        item={splitOffModal.item}
        target={splitOffModal.target}
        submitting={splitOffModal.submitting}
      />
    </div>
  );
};

export default PacklistTab;
